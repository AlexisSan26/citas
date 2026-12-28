"""
Página pública de citas (Fase 2). Sin login: el cliente solo conoce el slug del
negocio y, después de agendar, el token de su cita.

Anti-citas dobles (dos capas):
1. Dentro de la transacción se bloquea la fila del prestador con FOR UPDATE.
   Así las reservas de un mismo prestador se forman en fila, y la segunda ya
   ve la cita de la primera al recalcular las horas libres (evita traslapes
   de servicios largos, que el UNIQUE solo no detecta).
2. UNIQUE(prestador_id, fecha, hora_activa) en la tabla citas como respaldo.
"""
import io
import proteccion_reservas
from suscripciones import fundador_disponible
import os
import hashlib
import re
import secrets
import logging
from datetime import date, datetime, timedelta
from typing import Literal
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Path, Response
from mysql.connector import IntegrityError
from PIL import Image
from database import conectar_bd, cerrar_recursos, revertir_transaccion, es_error_bloqueo_mysql
from auth import limiter, clave_red
from models import ConsultaIntento, ReservaPublica, CotizarServicio, Reprogramacion
from cotizaciones import crear_cotizacion, CotizacionInvalida
from reglas_citas import (NO_DISPONIBLE, resumen_cotizacion, detalle_paquete, duracion_cita,
                          validar_prestador_historico, hhmm, intervalo_cita,
                          paquete_con_cotizacion, ya_empezo, registrar_movimiento)
from disponibilidad import horas_libres, ahora_mx, DIAS_CLIENTE
import push
from zonas import local, revisar, instante, CENTRO

logger = logging.getLogger(__name__)
router = APIRouter()

TokenCita = Path(pattern=r"^[0-9a-f]{32}$")
MAX_CITAS_POR_CLIENTE = 2   # citas próximas por WhatsApp en cada negocio (solo página pública)
LIMITE_DIARIO_AGENDAR = "20/day"   # intentos de agendar por IP en cada negocio
LIMITE_ALCANZADO = (f"Ya tienes {MAX_CITAS_POR_CLIENTE} citas próximas. Para agendar otra, primero cancela una "
                    "desde «Mis citas» o desde el enlace de confirmación.")


# ─── Helpers ──────────────────────────────────────────────────────────────────


def _negocio_activo(cursor, slug: str, bloquear=False) -> dict:
    """Negocio activo y con la mensualidad al día; si no, 404 (el público no ve el motivo)."""
    cursor.execute(
        "SELECT id, nombre, whatsapp, vence_el, zona_horaria FROM negocios "
        "WHERE slug = %s AND activo = 1 AND publicado = 1" + (" FOR SHARE" if bloquear else ""),
        (slug,)
    )
    negocio = cursor.fetchone()
    if not negocio or (negocio['vence_el'] is not None and negocio['vence_el'] < ahora_mx().date()):
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return negocio



def _cita_por_token(cursor, token: str, bloquear: bool = False) -> dict:
    sql = """
        SELECT c.id, c.negocio_id, c.prestador_id, c.servicio_id, c.cliente_nombre, c.cliente_telefono,
               c.fecha, c.hora_inicio, c.hora_fin, c.estado,
               (SELECT COUNT(*) FROM movimientos_cita m WHERE m.negocio_id=c.negocio_id AND m.cita_id=c.id) AS version,
               n.nombre AS negocio, n.slug, n.whatsapp, n.activo AS negocio_activo, n.vence_el, n.zona_horaria,
               COALESCE(c.prestador_nombre, p.nombre) AS prestador,
               COALESCE(c.servicio_nombre, s.nombre) AS servicio, COALESCE(c.precio, s.precio) AS precio
        FROM citas c
        JOIN negocios n ON n.id = c.negocio_id
        JOIN prestadores p ON p.id = c.prestador_id AND p.negocio_id = c.negocio_id
        JOIN servicios s ON s.id = c.servicio_id AND s.negocio_id = c.negocio_id
        WHERE c.token = %s
    """
    if bloquear:
        sql += " FOR UPDATE OF c"
    cursor.execute(sql, (token,))
    cita = cursor.fetchone()
    if not cita:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    cursor.execute("SELECT nombre, precio, duracion_min FROM cita_extras WHERE negocio_id = %s AND cita_id = %s",
                   (cita["negocio_id"], cita["id"]))
    cita["extras"] = [{**e, "precio": float(e["precio"])} for e in cursor.fetchall()]
    return cita






TELEFONO_BLOQUEADO = "No se pudo agendar con este número. Comunícate con el negocio por WhatsApp."


def _telefonos_bloqueados() -> set[str]:
    """Números de 10 dígitos de la variable TELEFONOS_BLOQUEADOS (separados por coma, con o sin lada 52)."""
    crudo = os.getenv("TELEFONOS_BLOQUEADOS", "")
    digitos = (re.sub(r"\D", "", t) for t in crudo.split(","))
    return {d[-10:] for d in digitos if d}


def _telefono_bloqueado_en_negocio(cursor, id_negocio: int, telefono: str) -> bool:
    cursor.execute("SELECT 1 FROM telefonos_bloqueados WHERE negocio_id = %s AND telefono = %s",
                   (id_negocio, telefono))
    return cursor.fetchone() is not None


def _bloqueada_para_mover(cursor, cita):
    telefono = cita["cliente_telefono"]
    return bool(telefono) and (telefono in _telefonos_bloqueados()
                               or _telefono_bloqueado_en_negocio(cursor, cita["negocio_id"], telefono))


def _validar_limite_cliente(cursor, id_negocio: int, telefono: str, zona=CENTRO):
    """Solo cuentan las citas activas que todavía no empiezan."""
    ahora = local(ahora_mx(), zona)
    fecha = ahora.date()
    cursor.execute("""
        SELECT COUNT(*) AS total FROM citas
        WHERE negocio_id = %s AND cliente_telefono = %s AND estado = 'activa'
          AND (fecha > %s OR (fecha = %s AND hora_inicio > %s))
    """, (id_negocio, telefono, fecha, fecha, ahora.time()))
    if cursor.fetchone()['total'] >= MAX_CITAS_POR_CLIENTE:
        raise HTTPException(status_code=409, detail=LIMITE_ALCANZADO, headers={"X-Codigo-Reserva": "LIMITE_CITAS"})


def _bloquear_limite_cliente(cursor, id_negocio: int, telefono: str) -> str:
    """Serializa solo las reservas del mismo WhatsApp dentro del mismo negocio.

    GET_LOCK es de ámbito de conexión (no de transacción), por eso debe liberarse
    explícitamente en el finally del endpoint, incluso después de commit/rollback.
    """
    cursor.execute("SELECT DATABASE() AS esquema")
    fila_esquema = cursor.fetchone()
    esquema = fila_esquema["esquema"] if fila_esquema else None
    if not esquema:
        raise HTTPException(status_code=503, detail="No se pudo validar el límite de reservas. Inténtalo de nuevo.")
    huella = hashlib.sha256(
        f"{esquema}:{id_negocio}:{telefono}".encode("utf-8")
    ).hexdigest()[:48]
    # GET_LOCK es global en el servidor MySQL y limita el nombre a 64 caracteres.
    # El hash incluye esquema + tenant + teléfono y el nombre final mide 63.
    nombre = f"agenda_cliente:{huella}"
    cursor.execute("SELECT GET_LOCK(%s, 5) AS adquirido", (nombre,))
    fila = cursor.fetchone()
    if not fila or fila["adquirido"] != 1:
        raise HTTPException(status_code=503, detail="No se pudo validar el límite de reservas. Inténtalo de nuevo.")
    return nombre


def _respuesta_cita(cita: dict, token: str) -> dict:
    """La referencia del profesional es la misma del catálogo público."""
    return {
        "token": token,
        "zona_horaria": cita["zona_horaria"],
        "revisar_zona": revisar(cita, cita["zona_horaria"]),
        "version": cita["version"],
        "estado": cita['estado'],
        "negocio": cita['negocio'],
        "slug": cita['slug'],
        "whatsapp_negocio": cita['whatsapp'],
        "prestador": cita['prestador'],
        "prestador_id": cita["prestador_id"],
        "servicio": cita['servicio'],
        "precio": float(cita['precio']),
        "extras": cita.get("extras", []),
        "cliente_nombre": cita['cliente_nombre'],
        "fecha": cita['fecha'].isoformat(),
        "hora_inicio": hhmm(cita['hora_inicio']),
        "hora_fin": hhmm(cita['hora_fin']),
        "duracion_min": duracion_cita(cita),
    }


def _validar_cita_modificable(cita: dict, *, cancelar: bool = False):
    if cita['estado'] != 'activa':
        raise HTTPException(status_code=409, detail="Esta cita ya no está activa")
    if ya_empezo(cita, cita["zona_horaria"]):
        raise HTTPException(status_code=409, detail="Esta cita ya pasó y no se puede modificar")
    if not cita['negocio_activo'] or (not cancelar and cita['vence_el'] is not None and cita['vence_el'] < ahora_mx().date()):
        raise HTTPException(status_code=404, detail="Negocio no encontrado")


@router.get("/publico/{slug}")
@limiter.limit("60/minute")
def info_negocio(request: Request, slug: str):
    """Todo lo que necesita la página de citas para dibujarse: apariencia, servicios y prestadores activos."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        negocio = _negocio_activo(cursor, slug)
        cursor.execute("""
            SELECT nombre, tipo, whatsapp, plantilla, tema, color_principal, color_fondo,
                   logo_url, portada_url, mensaje_bienvenida, instagram, direccion
            FROM negocios WHERE id = %s
        """, (negocio['id'],))
        info = cursor.fetchone()

        cursor.execute("SELECT id, padre_id, nombre, precio, duracion_min FROM servicios "
                       "WHERE negocio_id = %s AND activo = 1 ORDER BY nombre", (negocio['id'],))
        filas_servicios = cursor.fetchall()
        cursor.execute("SELECT id, servicio_id, nombre, precio, duracion_min FROM servicio_extras "
                       "WHERE negocio_id = %s AND activo = 1 ORDER BY orden, nombre", (negocio['id'],))
        extras_por_servicio = {}
        for extra in cursor.fetchall():
            extras_por_servicio.setdefault(extra["servicio_id"], []).append(
                {**extra, "precio": float(extra["precio"])})
        servicios_por_padre = {}
        for fila in filas_servicios:
            if fila["padre_id"] is not None:
                servicios_por_padre.setdefault(fila["padre_id"], []).append(
                    {**fila, "precio": float(fila["precio"]), "variantes": [], "extras": []})
        servicios = []
        for fila in filas_servicios:
            if fila["padre_id"] is None:
                variantes = servicios_por_padre.get(fila["id"], [])
                servicios.append({
                    **fila, "precio": float(fila["precio"]),
                    "variantes": variantes,
                    "extras": extras_por_servicio.get(fila["id"], []),
                    "desde": min((v["precio"] for v in variantes), default=float(fila["precio"])),
                })

        cursor.execute("SELECT id, nombre FROM prestadores WHERE negocio_id = %s AND activo = 1 ORDER BY nombre",
                       (negocio['id'],))
        prestadores = cursor.fetchall()

        cursor.execute("""
            SELECT ps.prestador_id, ps.servicio_id
            FROM prestador_servicios ps
            JOIN prestadores p
              ON p.id = ps.prestador_id AND p.negocio_id = ps.negocio_id
            JOIN servicios s
              ON s.id = ps.servicio_id AND s.negocio_id = ps.negocio_id
            WHERE ps.negocio_id = %s AND p.activo = 1 AND s.activo = 1
        """, (negocio['id'],))
        hace = {}
        for fila in cursor.fetchall():
            hace.setdefault(fila['prestador_id'], []).append(fila['servicio_id'])

        # Días de la semana con horario (0 = lunes): la página apaga los que no se trabajan.
        cursor.execute("""
            SELECT DISTINCT h.prestador_id, h.dia_semana
            FROM horarios h
            JOIN prestadores p ON p.id = h.prestador_id
            WHERE p.negocio_id = %s AND p.activo = 1
        """, (negocio['id'],))
        trabaja = {}
        for fila in cursor.fetchall():
            trabaja.setdefault(fila['prestador_id'], []).append(fila['dia_semana'])

        return {
            **info,
            "zona_horaria": negocio["zona_horaria"],
            "max_dias_adelante": DIAS_CLIENTE,
            "turnstile_site_key": proteccion_reservas.clave_publica(),
            "slug": slug,
            "servicios": servicios,
            "prestadores": [{**p, "servicio_ids": sorted(hace.get(p['id'], [])),
                             "dias": sorted(trabaja.get(p['id'], []))} for p in prestadores],
        }
    finally:
        cerrar_recursos(cursor, conexion)


@router.get("/publico/{slug}/imagen/{tipo}")
@limiter.limit("120/minute")
def ver_imagen(request: Request, slug: str, tipo: Literal["logo", "portada"]):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        # Antes de publicar, solo la URL exacta de vista previa entregada al dueño.
        version = request.query_params.get("v", "")
        previa = f"/publico/{slug}/imagen/{tipo}?v={version}" if re.fullmatch("[a-f0-9]{32}", version) else None
        cursor.execute(f"""
            SELECT i.mime, i.datos, n.publicado FROM negocios n
            JOIN imagenes i ON i.negocio_id=n.id AND i.tipo=%s
            WHERE n.slug=%s AND n.activo=1 AND (n.vence_el IS NULL OR n.vence_el>=%s)
              AND (n.publicado=1 OR BINARY n.{tipo}_url=BINARY %s)
        """, (tipo, slug, ahora_mx().date(), previa))
        imagen = cursor.fetchone()
        if not imagen:
            raise HTTPException(status_code=404, detail="Imagen no encontrada")
        return Response(content=bytes(imagen['datos']), media_type=imagen['mime'], headers={
            "Cache-Control": "public, max-age=31536000, immutable" if imagen["publicado"] else "private, no-store",
            "X-Content-Type-Options": "nosniff",
        })
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Endpoints ────────────────────────────────────────────────────────────────
def _icono_cuadrado(datos: bytes, lado: int, maskable: bool) -> bytes:
    """Centra el logo en un cuadro blanco y lo entrega como PNG, para el icono de la app."""
    logo = Image.open(io.BytesIO(datos)).convert("RGBA")
    # El icono «maskable» de Android se recorta: el logo va más chico para que no pierda orillas
    maximo = int(lado * (0.7 if maskable else 1))
    escala = maximo / max(logo.size)
    logo = logo.resize((max(1, round(logo.width * escala)), max(1, round(logo.height * escala))), Image.LANCZOS)
    cuadro = Image.new("RGBA", (lado, lado), "white")
    cuadro.alpha_composite(logo, ((lado - logo.width) // 2, (lado - logo.height) // 2))
    salida = io.BytesIO()
    cuadro.convert("RGB").save(salida, "PNG")
    return salida.getvalue()


@router.get("/publico/{slug}/icono/{lado}")
@limiter.limit("120/minute")
def ver_icono(request: Request, slug: str, lado: Literal["192", "512"], maskable: bool = False):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        negocio = _negocio_activo(cursor, slug)
        cursor.execute("SELECT datos FROM imagenes WHERE negocio_id = %s AND tipo = 'logo'", (negocio['id'],))
        imagen = cursor.fetchone()
    finally:
        cerrar_recursos(cursor, conexion)
    if not imagen:
        raise HTTPException(status_code=404, detail="Imagen no encontrada")
    try:
        png = _icono_cuadrado(bytes(imagen['datos']), int(lado), maskable)
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status_code=404, detail="Imagen no válida")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})




@router.post("/publico/{slug}/cotizar")
@limiter.limit("30/minute")
def cotizar_servicio(request: Request, slug: str, datos: CotizarServicio):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        negocio = _negocio_activo(cursor, slug)
        paquete = detalle_paquete(cursor, negocio["id"], datos.prestador_id,
                                   datos.servicio_id, datos.extras_ids)
        payload = {"negocio_id": int(negocio["id"]), "prestador_id": int(datos.prestador_id),
                   **resumen_cotizacion(paquete)}
        try:
            token = crear_cotizacion(payload)
        except CotizacionInvalida:
            raise HTTPException(status_code=503, detail="Las cotizaciones seguras no están configuradas")
        servicio = " · ".join(filter(None, (paquete["raiz_nombre"], paquete["servicio_nombre"])))
        return {"cotizacion_token": token, "precio": float(paquete["precio_total"]),
                "servicio": servicio, "prestador": paquete["prestador_nombre"],
                "duracion_min": paquete["duracion_min"], "extras": paquete["extras"]}
    finally:
        cerrar_recursos(cursor, conexion)


@router.get("/publico/{slug}/horas_libres")
@limiter.limit("60/minute")
def ver_horas_libres(request: Request, slug: str, prestador_id: int, fecha: date,
                     servicio_id: int | None = None, cotizacion: str | None = None):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        negocio = _negocio_activo(cursor, slug)
        if cotizacion:
            paquete = paquete_con_cotizacion(cursor, negocio["id"], prestador_id, servicio_id, cotizacion)
        else:
            if servicio_id is None:
                raise HTTPException(status_code=422, detail="Selecciona un servicio")
            # Usar la misma validación de paquetes que al cotizar/agendar evita
            # mostrar horarios para un servicio padre que exige elegir variante.
            paquete = detalle_paquete(cursor, negocio["id"], prestador_id, servicio_id)
        duracion = paquete["duracion_min"]
        ocupadas = []
        horas = horas_libres(cursor, prestador_id, fecha, duracion, ocupadas=ocupadas, zona=negocio["zona_horaria"])
        return {
            "fecha": fecha.isoformat(),
            "duracion_min": duracion,
            "horas": horas,
            "ocupadas": ocupadas,
        }
    finally:
        cerrar_recursos(cursor, conexion)


def _clave_ip_negocio(request: Request) -> str:
    """La misma IP cuenta por separado en cada negocio. El parámetro debe llamarse `request` (slowapi lo exige)."""
    slug = request.path_params["slug"]
    # Una sola clave por dirección, incluso con collations que ignoran mayúsculas y acentos.
    if not re.fullmatch(r"[A-Za-z0-9-]{1,60}", slug):
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return f"{clave_red(request)}:{slug.lower()}"


def _huella(texto):
    return hashlib.sha256(texto.encode()).digest()


def _resultado_intento(cursor, negocio_id, intento, solicitud=None):
    cursor.execute("""
        SELECT i.solicitud, i.token_huella, i.vence_utc > UTC_TIMESTAMP() AS vigente, c.token
        FROM intentos_reserva i JOIN citas c ON c.negocio_id=i.negocio_id AND c.id=i.cita_id
        WHERE i.negocio_id=%s AND i.intento=%s
    """, (negocio_id, intento))
    fila = cursor.fetchone()
    if not fila:
        return None
    if solicitud is not None and solicitud != fila["solicitud"]:
        raise HTTPException(409, "El intento ya corresponde a otra reserva.")
    token = fila["token"]
    if not fila["vigente"] or not token or _huella(token) != fila["token_huella"]:
        raise HTTPException(410, "Consulta tu reserva con el negocio.")
    cita = _cita_por_token(cursor, token)
    if cita["estado"] != "activa" or not cita["negocio_activo"]:
        raise HTTPException(410, "Consulta tu reserva con el negocio.")
    return _respuesta_cita(cita, token)


@router.post("/publico/{slug}/consultar-intento")
@limiter.limit("30/minute")
def consultar_intento(request: Request, slug: str, datos: ConsultaIntento):
    """Solo lectura. El identificador privado se recibe en el cuerpo, nunca en la URL."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT id FROM negocios WHERE slug=%s AND activo=1", (slug,))
        negocio = cursor.fetchone()
        resultado = negocio and _resultado_intento(cursor, negocio["id"], _huella(datos.intento_id))
        if not resultado:
            raise HTTPException(404, "Aún no se pudo comprobar la reserva.")
        return resultado
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/publico/{slug}/agendar")
@limiter.limit("10/minute")
@limiter.limit(lambda: LIMITE_DIARIO_AGENDAR, key_func=_clave_ip_negocio)
def agendar(request: Request, slug: str, datos: ReservaPublica, background_tasks: BackgroundTasks):
    if datos.campo_extra:   # campo trampa lleno = bot: se rechaza sin tocar la base
        logger.warning("Campo trampa lleno en reserva pública")
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE, headers={"X-Codigo-Reserva": "HORA_OCUPADA"})
    if datos.cliente_telefono in _telefonos_bloqueados():
        raise HTTPException(status_code=403, detail=TELEFONO_BLOQUEADO, headers={"X-Codigo-Reserva": "CONTACTAR_NEGOCIO"})
    proteccion_reservas.verificar(datos.turnstile)
    conexion = conectar_bd()
    cursor = None
    bloqueo_cliente = None
    try:
        cursor = conexion.cursor(dictionary=True)
        # READ COMMITTED: después de esperar el candado, la consulta de horas libres
        # ve las citas que otra reserva acaba de confirmar.
        conexion.start_transaction(isolation_level="READ COMMITTED")

        negocio = _negocio_activo(cursor, slug, bloquear=True)
        if datos.intento_id:
            intento = _huella(datos.intento_id)
            solicitud = _huella(datos.model_dump_json(exclude={"intento_id", "turnstile"}))
            previa = _resultado_intento(cursor, negocio["id"], intento, solicitud)
            if previa:
                return previa
        if _telefono_bloqueado_en_negocio(cursor, negocio['id'], datos.cliente_telefono):
            raise HTTPException(status_code=403, detail=TELEFONO_BLOQUEADO, headers={"X-Codigo-Reserva": "CONTACTAR_NEGOCIO"})
        if datos.cotizacion_token:
            paquete = paquete_con_cotizacion(cursor, negocio["id"], datos.prestador_id,
                                              datos.servicio_id, datos.cotizacion_token, bloquear=True)
        else:
            paquete = detalle_paquete(cursor, negocio["id"], datos.prestador_id,
                                      datos.servicio_id, bloquear=True)
        duracion = paquete["duracion_min"]
        # El candado es por negocio + teléfono: impide que dos prestadores
        # acepten simultáneamente una tercera cita para el mismo cliente.
        bloqueo_cliente = _bloquear_limite_cliente(cursor, negocio["id"], datos.cliente_telefono)
        if datos.intento_id:
            # Tras esperar al prestador y al cliente, otra petición pudo confirmar.
            previa = _resultado_intento(cursor, negocio["id"], intento, solicitud)
            if previa:
                return previa
        _validar_limite_cliente(cursor, negocio['id'], datos.cliente_telefono, negocio["zona_horaria"])
        if datos.hora not in horas_libres(cursor, datos.prestador_id, datos.fecha, duracion, zona=negocio["zona_horaria"]):
            raise HTTPException(status_code=409, detail=NO_DISPONIBLE, headers={"X-Codigo-Reserva": "HORA_OCUPADA"})

        inicio, fin = intervalo_cita(datos.hora, duracion)
        token = secrets.token_hex(16)
        cursor.execute("""
            INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre,
                               cliente_telefono, fecha, hora_inicio, hora_fin, token, precio,
                               servicio_nombre, prestador_nombre)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (negocio['id'], datos.prestador_id, datos.servicio_id, datos.cliente_nombre,
              datos.cliente_telefono, datos.fecha, inicio, fin, token, paquete["precio_total"],
              paquete["servicio_nombre"], paquete["prestador_nombre"]))
        id_cita = cursor.lastrowid
        proteccion_reservas.registrar(cursor, negocio["id"], id_cita)
        if datos.intento_id:
            cursor.execute("""
                INSERT INTO intentos_reserva (negocio_id, intento, solicitud, token_huella, cita_id, vence_utc)
                VALUES (%s, %s, %s, %s, %s, UTC_TIMESTAMP() + INTERVAL 30 MINUTE)
            """, (negocio["id"], intento, solicitud, _huella(token), id_cita))
        for extra in paquete["extras"]:
            cursor.execute("""
                INSERT INTO cita_extras (negocio_id, cita_id, extra_id, nombre, precio, duracion_min)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (negocio["id"], id_cita, extra["id"], extra["nombre"],
                  extra["precio"], extra["duracion_min"]))

        cursor.execute("""
            INSERT INTO primeras_reservas (negocio_id, fecha) VALUES (%s,%s)
            ON DUPLICATE KEY UPDATE fecha=fecha
        """, (negocio["id"], local(ahora_mx(), negocio["zona_horaria"]).date()))
        cita = _cita_por_token(cursor, token)
        conexion.commit()
        background_tasks.add_task(push.avisar_nueva_cita, negocio['id'], cita)  # aviso al celular del dueño
        return _respuesta_cita(cita, token)
    except IntegrityError:
        revertir_transaccion(conexion, "routers/publico.py")  # respaldo: el UNIQUE detectó la cita doble
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE, headers={"X-Codigo-Reserva": "HORA_OCUPADA"})
    except HTTPException:
        revertir_transaccion(conexion, "routers/publico.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/publico.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al agendar cita")
        raise HTTPException(status_code=500, detail="Error al agendar la cita")
    finally:
        if cursor:
            if bloqueo_cliente:
                try:
                    cursor.execute("SELECT RELEASE_LOCK(%s)", (bloqueo_cliente,))
                    cursor.fetchone()  # consumir el resultado para no dejar el cursor con filas pendientes
                except Exception:
                    logger.exception("No se pudo liberar el candado del límite de cliente")
        cerrar_recursos(cursor, conexion)


@router.get("/cita/{token}")
@limiter.limit("30/minute")
def ver_cita(request: Request, token: str = TokenCita):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cita = _cita_por_token(cursor, token)
        ahora = ahora_mx()
        fin = datetime.combine(cita["fecha"], datetime.min.time()) + cita["hora_fin"]
        if (cita["estado"] != "activa" or not cita["negocio_activo"]
                or instante(ahora, CENTRO) >= instante(fin, cita["zona_horaria"]) + timedelta(hours=24)):
            raise HTTPException(status_code=404, detail="Cita no encontrada")
        respuesta = _respuesta_cita(cita, token)
        respuesta["permite_reprogramar"] = ((cita["vence_el"] is None or cita["vence_el"] >= ahora.date())
                                             and not _bloqueada_para_mover(cursor, cita))
        return respuesta
    finally:
        cerrar_recursos(cursor, conexion)

@router.get("/cita/{token}/horas_libres")
@limiter.limit("60/minute")
def horas_libres_de_mi_cita(request: Request, fecha: date, token: str = TokenCita):
    """Horas libres para cambiar una cita: mismo prestador y servicio, y la propia
    cita no cuenta como ocupada (así se puede mover media hora dentro del mismo horario)."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cita = _cita_por_token(cursor, token)
        _validar_cita_modificable(cita)
        if _bloqueada_para_mover(cursor, cita):
            raise HTTPException(403, "Para cambiar la hora, comunícate con el negocio.")
        validar_prestador_historico(cursor, cita['negocio_id'], cita['prestador_id'])
        duracion = duracion_cita(cita)
        ocupadas = []
        horas = horas_libres(cursor, cita['prestador_id'], fecha, duracion, excluir_cita_id=cita['id'],
                             ocupadas=ocupadas, zona=cita["zona_horaria"])
        return {
            "fecha": fecha.isoformat(),
            "duracion_min": duracion,
            "horas": horas,
            "ocupadas": ocupadas,
        }
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/cita/{token}/cancelar")
@limiter.limit("10/minute")
def cancelar_cita(request: Request, background_tasks: BackgroundTasks, token: str = TokenCita):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        cita = _cita_por_token(cursor, token, bloquear=True)
        _validar_cita_modificable(cita, cancelar=True)
        cursor.execute("UPDATE citas SET estado = 'cancelada' WHERE id = %s", (cita['id'],))
        conexion.commit()
        cita['estado'] = 'cancelada'
        background_tasks.add_task(push.avisar_cita_cancelada, cita['negocio_id'], cita)  # aviso al dueño
        return {"estado": "cancelada"}
    except HTTPException:
        revertir_transaccion(conexion, "routers/publico.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/publico.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al cancelar cita")
        raise HTTPException(status_code=500, detail="Error al cancelar la cita")
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/cita/{token}/reprogramar")
@limiter.limit("10/minute")
def reprogramar_cita(request: Request, datos: Reprogramacion, background_tasks: BackgroundTasks,
                     token: str = TokenCita):
    """Mismo prestador y servicio, nueva fecha/hora. El enlace (token) no cambia."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")

        # Mismo orden de candados que agendar (primero prestador, luego cita)
        # para que dos operaciones nunca se esperen en círculo (deadlock).
        cita = _cita_por_token(cursor, token)
        validar_prestador_historico(cursor, cita['negocio_id'], cita['prestador_id'], bloquear=True)
        cita = _cita_por_token(cursor, token, bloquear=True)
        cursor.execute("SELECT zona_horaria FROM negocios WHERE id=%s FOR SHARE", (cita["negocio_id"],))
        cita["zona_horaria"] = cursor.fetchone()["zona_horaria"]
        _validar_cita_modificable(cita)
        if _bloqueada_para_mover(cursor, cita):
            raise HTTPException(403, "Para cambiar la hora, comunícate con el negocio.")
        if datos.version_esperada != cita["version"]:
            raise HTTPException(409, "La cita cambió. Vuelve a abrirla antes de moverla.")
        duracion = duracion_cita(cita)
        if datos.fecha == cita["fecha"] and datos.hora == hhmm(cita["hora_inicio"]):
            conexion.rollback()
            return {**_respuesta_cita(cita, token), "sin_cambios": True}
        antes = (cita['fecha'], cita['hora_inicio'])  # para el aviso al dueño

        libres = horas_libres(cursor, cita['prestador_id'], datos.fecha, duracion,
                              excluir_cita_id=cita['id'], zona=cita["zona_horaria"])
        if datos.hora not in libres:
            raise HTTPException(status_code=409, detail=NO_DISPONIBLE, headers={"X-Codigo-Reserva": "HORA_OCUPADA"})

        inicio, fin = intervalo_cita(datos.hora, duracion)
        registrar_movimiento(cursor, cita["negocio_id"], cita["id"], cita, datos, "cliente")
        cursor.execute("""
            UPDATE citas SET fecha = %s, hora_inicio = %s, hora_fin = %s, recordatorio_enviado = 0
            WHERE id = %s
        """, (datos.fecha, inicio, fin, cita['id']))

        cita = _cita_por_token(cursor, token)
        conexion.commit()
        background_tasks.add_task(push.avisar_cita_reprogramada, cita['negocio_id'], cita, antes)  # aviso al dueño
        return _respuesta_cita(cita, token)
    except IntegrityError:
        revertir_transaccion(conexion, "routers/publico.py")
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE, headers={"X-Codigo-Reserva": "HORA_OCUPADA"})
    except HTTPException:
        revertir_transaccion(conexion, "routers/publico.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/publico.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al reprogramar cita")
        raise HTTPException(status_code=500, detail="Error al reprogramar la cita")
    finally:
        cerrar_recursos(cursor, conexion)


@router.get("/comercial/oferta")
def oferta(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with conectar_bd() as conexion, conexion.cursor(dictionary=True) as cursor:
        return {"fundador_disponible": fundador_disponible(cursor)}


@router.post("/comercial/clic/{accion}", status_code=204)
def contar_clic(accion: Literal["probar", "demo"]):
    with conectar_bd() as conexion, conexion.cursor() as cursor:
        cursor.execute("""
            INSERT INTO clics_portada (accion,total) VALUES (%s,1)
            ON DUPLICATE KEY UPDATE total=total+1
        """, (accion,))
        conexion.commit()
