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
from auth import limiter, _ip_cliente
from models import CitaNueva, CotizarServicio, Reprogramacion
from cotizaciones import crear_cotizacion, leer_cotizacion, CotizacionInvalida
from decimal import Decimal
from disponibilidad import horas_libres, ahora_mx
import push

logger = logging.getLogger(__name__)
router = APIRouter()

TokenCita = Path(pattern=r"^[0-9a-f]{32}$")
NO_DISPONIBLE = "Esa hora ya no está disponible. Elige otra."
MAX_CITAS_POR_CLIENTE = 2   # citas próximas por WhatsApp en cada negocio (solo página pública)
LIMITE_DIARIO_AGENDAR = "20/day"   # intentos de agendar por IP en cada negocio (en memoria: se reinicia al reiniciar el servidor)
LIMITE_ALCANZADO = (f"Ya tienes {MAX_CITAS_POR_CLIENTE} citas próximas. Para agendar otra, primero cancela una "
                    "desde «Mis citas» o desde el enlace de confirmación.")


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _hhmm(td: timedelta) -> str:
    minutos = int(td.total_seconds() // 60)
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _negocio_activo(cursor, slug: str) -> dict:
    """Negocio activo y con la mensualidad al día; si no, 404 (el público no ve el motivo)."""
    cursor.execute(
        "SELECT id, nombre, whatsapp, vence_el FROM negocios WHERE slug = %s AND activo = 1",
        (slug,)
    )
    negocio = cursor.fetchone()
    if not negocio or (negocio['vence_el'] is not None and negocio['vence_el'] < ahora_mx().date()):
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return negocio


def _duracion_servicio(cursor, id_negocio: int, prestador_id: int, servicio_id: int,
                       bloquear: bool = False) -> int:
    """Valida que prestador y servicio sean de ESTE negocio, estén activos y que el
    prestador haga ese servicio. Devuelve la duración en minutos.
    bloquear=True: FOR UPDATE sobre la fila del prestador (solo dentro de transacción)."""
    sql = """
        SELECT s.duracion_min
        FROM prestadores p
        JOIN servicios s ON s.id = %s
        JOIN prestador_servicios ps ON ps.prestador_id = p.id AND ps.negocio_id = p.negocio_id
          AND ps.servicio_id IN (s.id, COALESCE(s.padre_id, s.id))
        WHERE p.id = %s
          AND p.negocio_id = %s AND s.negocio_id = %s
          AND p.activo = 1 AND s.activo = 1
          AND (s.padre_id IS NULL OR EXISTS (
              SELECT 1 FROM servicios sp
              WHERE sp.id = s.padre_id AND sp.negocio_id = s.negocio_id AND sp.activo = 1
          ))
    """
    if bloquear:
        sql += " FOR UPDATE OF p"
    cursor.execute(sql, (servicio_id, prestador_id, id_negocio, id_negocio))
    fila = cursor.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador")
    return int(fila['duracion_min'])


def _cita_por_token(cursor, token: str, bloquear: bool = False) -> dict:
    sql = """
        SELECT c.id, c.negocio_id, c.prestador_id, c.servicio_id, c.cliente_nombre,
               c.fecha, c.hora_inicio, c.hora_fin, c.estado,
               n.nombre AS negocio, n.slug, n.whatsapp, n.activo AS negocio_activo, n.vence_el,
               p.nombre AS prestador, s.nombre AS servicio, COALESCE(c.precio, s.precio) AS precio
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


def _duracion_cita(cita: dict) -> int:
    """Minutos con los que se agendó: al mover la cita no cambia aunque el servicio haya cambiado."""
    return int((cita['hora_fin'] - cita['hora_inicio']).total_seconds() // 60)


def _ya_empezo(cita: dict) -> bool:
    return datetime.combine(cita['fecha'], datetime.min.time()) + cita['hora_inicio'] <= ahora_mx()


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


def _validar_limite_cliente(cursor, id_negocio: int, telefono: str):
    """Solo cuentan las citas activas que todavía no empiezan."""
    ahora = ahora_mx()
    fecha = ahora.date()
    cursor.execute("""
        SELECT COUNT(*) AS total FROM citas
        WHERE negocio_id = %s AND cliente_telefono = %s AND estado = 'activa'
          AND (fecha > %s OR (fecha = %s AND hora_inicio > %s))
    """, (id_negocio, telefono, fecha, fecha, ahora.time()))
    if cursor.fetchone()['total'] >= MAX_CITAS_POR_CLIENTE:
        raise HTTPException(status_code=409, detail=LIMITE_ALCANZADO)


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
    """Lo que ve el cliente (sin su teléfono ni ids internos)."""
    return {
        "token": token,
        "estado": cita['estado'],
        "negocio": cita['negocio'],
        "slug": cita['slug'],
        "whatsapp_negocio": cita['whatsapp'],
        "prestador": cita['prestador'],
        "servicio": cita['servicio'],
        "precio": float(cita['precio']),
        "extras": cita.get("extras", []),
        "cliente_nombre": cita['cliente_nombre'],
        "fecha": cita['fecha'].isoformat(),
        "hora_inicio": _hhmm(cita['hora_inicio']),
        "hora_fin": _hhmm(cita['hora_fin']),
    }


def _validar_cita_modificable(cita: dict):
    if cita['estado'] != 'activa':
        raise HTTPException(status_code=409, detail="Esta cita ya no está activa")
    if _ya_empezo(cita):
        raise HTTPException(status_code=409, detail="Esta cita ya pasó y no se puede modificar")
    if not cita['negocio_activo'] or (cita['vence_el'] is not None and cita['vence_el'] < ahora_mx().date()):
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
        negocio = _negocio_activo(cursor, slug)
        cursor.execute("SELECT mime, datos FROM imagenes WHERE negocio_id = %s AND tipo = %s",
                       (negocio['id'], tipo))
        imagen = cursor.fetchone()
        if not imagen:
            raise HTTPException(status_code=404, detail="Imagen no encontrada")
        return Response(content=bytes(imagen['datos']), media_type=imagen['mime'], headers={
            "Cache-Control": "public, max-age=31536000, immutable",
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



def _detalle_paquete(cursor, id_negocio: int, prestador_id: int, servicio_id: int,
                     extras_ids: list[int] | None = None, bloquear: bool = False) -> dict:
    """Valida servicio/variante y extras del mismo negocio; calcula precio y duración en servidor."""
    extras_ids = sorted(set(extras_ids or []))
    if bloquear:
        # Orden global de candados: prestador -> familia de servicios -> extras.
        cursor.execute(
            "SELECT id FROM prestadores WHERE id = %s AND negocio_id = %s FOR UPDATE",
            (prestador_id, id_negocio)
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador")
        cursor.execute(
            "SELECT padre_id FROM servicios WHERE id = %s AND negocio_id = %s",
            (servicio_id, id_negocio)
        )
        fila_servicio = cursor.fetchone()
        if not fila_servicio:
            raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador")
        raiz_id_bloqueo = int(fila_servicio["padre_id"] or servicio_id)
        cursor.execute(
            "SELECT id FROM servicios WHERE negocio_id = %s AND (id = %s OR padre_id = %s) "
            "ORDER BY id FOR UPDATE",
            (id_negocio, raiz_id_bloqueo, raiz_id_bloqueo)
        )
        cursor.fetchall()

    sql = """
        SELECT s.id, s.negocio_id, s.padre_id, s.nombre, s.precio, s.duracion_min
        FROM servicios s
        JOIN prestadores p ON p.id = %s AND p.negocio_id = s.negocio_id AND p.activo = 1
        JOIN prestador_servicios ps ON ps.prestador_id = p.id AND ps.negocio_id = p.negocio_id
          AND ps.servicio_id IN (s.id, COALESCE(s.padre_id, s.id))
        WHERE s.id = %s AND s.negocio_id = %s AND s.activo = 1
          AND (s.padre_id IS NULL OR EXISTS (
              SELECT 1 FROM servicios sp
              WHERE sp.id = s.padre_id AND sp.negocio_id = s.negocio_id AND sp.activo = 1
          ))
    """
    cursor.execute(sql, (prestador_id, servicio_id, id_negocio))
    servicio = cursor.fetchone()
    if not servicio:
        raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador")

    raiz_id = int(servicio["padre_id"] or servicio["id"])
    if servicio["padre_id"] is None:
        cursor.execute("SELECT 1 FROM servicios WHERE negocio_id = %s AND padre_id = %s AND activo = 1 LIMIT 1",
                       (id_negocio, servicio_id))
        if cursor.fetchone():
            raise HTTPException(status_code=422, detail="Elige una variante de este servicio")

    extras = []
    if extras_ids:
        placeholders = ",".join(["%s"] * len(extras_ids))
        cursor.execute(
            f"SELECT id, nombre, precio, duracion_min FROM servicio_extras "
            f"WHERE negocio_id = %s AND servicio_id = %s AND activo = 1 AND id IN ({placeholders}) "
            "ORDER BY id",
            [id_negocio, raiz_id, *extras_ids]
        )
        extras = cursor.fetchall()
        if len(extras) != len(extras_ids):
            raise HTTPException(status_code=422, detail="Uno o más extras ya no están disponibles")

    precio_base = Decimal(str(servicio["precio"]))
    duracion_base = int(servicio["duracion_min"])
    precio_total = precio_base + sum((Decimal(str(e["precio"])) for e in extras), Decimal("0"))
    duracion_total = duracion_base + sum(int(e["duracion_min"]) for e in extras)
    if duracion_total > 960:
        raise HTTPException(status_code=422, detail="La duración total supera el máximo permitido")
    return {
        "servicio_id": int(servicio["id"]),
        "raiz_id": raiz_id,
        "precio_base": f"{precio_base:.2f}",
        "duracion_base": duracion_base,
        "precio_total": f"{precio_total:.2f}",
        "duracion_min": duracion_total,
        "extras": [{"id": int(e["id"]), "nombre": e["nombre"],
                    "precio": f"{Decimal(str(e['precio'])):.2f}",
                    "duracion_min": int(e["duracion_min"])} for e in extras],
    }


@router.post("/publico/{slug}/cotizar")
@limiter.limit("30/minute")
def cotizar_servicio(request: Request, slug: str, datos: CotizarServicio):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        negocio = _negocio_activo(cursor, slug)
        paquete = _detalle_paquete(cursor, negocio["id"], datos.prestador_id,
                                   datos.servicio_id, datos.extras_ids)
        payload = {"negocio_id": int(negocio["id"]), "prestador_id": int(datos.prestador_id), **paquete}
        try:
            token = crear_cotizacion(payload)
        except CotizacionInvalida:
            raise HTTPException(status_code=503, detail="Las cotizaciones seguras no están configuradas")
        return {"cotizacion_token": token, "precio": float(paquete["precio_total"]),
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
            try:
                datos_cotizacion = leer_cotizacion(cotizacion)
            except CotizacionInvalida:
                raise HTTPException(status_code=422, detail="La cotización no es válida o ya venció")
            if (datos_cotizacion.get("negocio_id") != int(negocio["id"])
                    or datos_cotizacion.get("prestador_id") != prestador_id
                    or (servicio_id is not None and datos_cotizacion.get("servicio_id") != servicio_id)):
                raise HTTPException(status_code=422, detail="La cotización no corresponde a esta selección")
            # La firma protege el contenido, pero no congela el catálogo. Revalidamos
            # prestador, servicio, variante y extras contra el estado actual.
            paquete = _detalle_paquete(
                cursor, negocio["id"], prestador_id, datos_cotizacion["servicio_id"],
                [e["id"] for e in datos_cotizacion.get("extras", [])],
            )
            for campo in ("precio_base", "duracion_base", "precio_total", "duracion_min", "extras"):
                if paquete[campo] != datos_cotizacion.get(campo):
                    raise HTTPException(status_code=409, detail="El precio o la duración cambió. Vuelve a cotizar.")
            duracion = paquete["duracion_min"]
        else:
            if servicio_id is None:
                raise HTTPException(status_code=422, detail="Selecciona un servicio")
            # Usar la misma validación de paquetes que al cotizar/agendar evita
            # mostrar horarios para un servicio padre que exige elegir variante.
            paquete = _detalle_paquete(cursor, negocio["id"], prestador_id, servicio_id)
            duracion = paquete["duracion_min"]
        ocupadas = []
        horas = horas_libres(cursor, prestador_id, fecha, duracion, ocupadas=ocupadas)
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
    return f"{_ip_cliente(request)}:{slug.lower()}"


@router.post("/publico/{slug}/agendar")
@limiter.limit("10/minute")
@limiter.limit(lambda: LIMITE_DIARIO_AGENDAR, key_func=_clave_ip_negocio)
def agendar(request: Request, slug: str, datos: CitaNueva, background_tasks: BackgroundTasks):
    if datos.campo_extra:   # campo trampa lleno = bot: se rechaza sin tocar la base
        logger.warning("Campo trampa lleno (negocio %s, ip %s)", slug, _ip_cliente(request))
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
    if datos.cliente_telefono in _telefonos_bloqueados():
        raise HTTPException(status_code=403, detail=TELEFONO_BLOQUEADO)
    conexion = conectar_bd()
    cursor = None
    bloqueo_cliente = None
    try:
        cursor = conexion.cursor(dictionary=True)
        # READ COMMITTED: después de esperar el candado, la consulta de horas libres
        # ve las citas que otra reserva acaba de confirmar.
        conexion.start_transaction(isolation_level="READ COMMITTED")

        negocio = _negocio_activo(cursor, slug)
        if _telefono_bloqueado_en_negocio(cursor, negocio['id'], datos.cliente_telefono):
            raise HTTPException(status_code=403, detail=TELEFONO_BLOQUEADO)
        extras = []
        if datos.cotizacion_token:
            try:
                cotizacion = leer_cotizacion(datos.cotizacion_token)
            except CotizacionInvalida:
                raise HTTPException(status_code=422, detail="La cotización no es válida o ya venció")
            if (cotizacion.get("negocio_id") != int(negocio["id"])
                    or cotizacion.get("prestador_id") != datos.prestador_id
                    or cotizacion.get("servicio_id") != datos.servicio_id):
                raise HTTPException(status_code=422, detail="La cotización no corresponde a esta reserva")
            paquete = _detalle_paquete(cursor, negocio["id"], datos.prestador_id,
                                       datos.servicio_id, [e["id"] for e in cotizacion.get("extras", [])],
                                       bloquear=True)
            for campo in ("precio_base", "duracion_base", "precio_total", "duracion_min", "extras"):
                if paquete[campo] != cotizacion.get(campo):
                    raise HTTPException(status_code=409, detail="El precio o la duración cambió. Vuelve a cotizar.")
            extras = paquete["extras"]
            duracion = paquete["duracion_min"]
            precio_total = paquete["precio_total"]
        else:
            paquete = _detalle_paquete(cursor, negocio["id"], datos.prestador_id,
                                       datos.servicio_id, bloquear=True)
            duracion = paquete["duracion_min"]
            precio_total = paquete["precio_total"]
        # El candado es por negocio + teléfono: impide que dos prestadores
        # acepten simultáneamente una tercera cita para el mismo cliente.
        bloqueo_cliente = _bloquear_limite_cliente(cursor, negocio["id"], datos.cliente_telefono)
        _validar_limite_cliente(cursor, negocio['id'], datos.cliente_telefono)
        if datos.hora not in horas_libres(cursor, datos.prestador_id, datos.fecha, duracion):
            raise HTTPException(status_code=409, detail=NO_DISPONIBLE)

        inicio = datetime.strptime(datos.hora, "%H:%M")
        fin = inicio + timedelta(minutes=duracion)
        token = secrets.token_hex(16)
        cursor.execute("""
            INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre,
                               cliente_telefono, fecha, hora_inicio, hora_fin, token, precio)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (negocio['id'], datos.prestador_id, datos.servicio_id, datos.cliente_nombre,
              datos.cliente_telefono, datos.fecha, inicio.time(), fin.time(), token, precio_total))
        id_cita = cursor.lastrowid
        for extra in extras:
            cursor.execute("""
                INSERT INTO cita_extras (negocio_id, cita_id, extra_id, nombre, precio, duracion_min)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (negocio["id"], id_cita, extra["id"], extra["nombre"],
                  extra["precio"], extra["duracion_min"]))

        cita = _cita_por_token(cursor, token)
        conexion.commit()
        background_tasks.add_task(push.avisar_nueva_cita, negocio['id'], cita)  # aviso al celular del dueño
        return _respuesta_cita(cita, token)
    except IntegrityError:
        revertir_transaccion(conexion, "routers/publico.py")  # respaldo: el UNIQUE detectó la cita doble
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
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
        return _respuesta_cita(_cita_por_token(cursor, token), token)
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
        _duracion_servicio(cursor, cita['negocio_id'], cita['prestador_id'], cita['servicio_id'])   # siguen activos
        duracion = _duracion_cita(cita)
        ocupadas = []
        horas = horas_libres(cursor, cita['prestador_id'], fecha, duracion, excluir_cita_id=cita['id'],
                             ocupadas=ocupadas)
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
        _validar_cita_modificable(cita)
        cursor.execute("UPDATE citas SET estado = 'cancelada' WHERE id = %s", (cita['id'],))
        conexion.commit()
        cita['estado'] = 'cancelada'
        background_tasks.add_task(push.avisar_cita_cancelada, cita['negocio_id'], cita)  # aviso al dueño
        return _respuesta_cita(cita, token)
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
        _duracion_servicio(cursor, cita['negocio_id'], cita['prestador_id'],
                           cita['servicio_id'], bloquear=True)
        cita = _cita_por_token(cursor, token, bloquear=True)
        _validar_cita_modificable(cita)
        duracion = _duracion_cita(cita)
        antes = (cita['fecha'], cita['hora_inicio'])  # para el aviso al dueño

        libres = horas_libres(cursor, cita['prestador_id'], datos.fecha, duracion,
                              excluir_cita_id=cita['id'])
        if datos.hora not in libres:
            raise HTTPException(status_code=409, detail=NO_DISPONIBLE)

        inicio = datetime.strptime(datos.hora, "%H:%M")
        fin = inicio + timedelta(minutes=duracion)
        cursor.execute("""
            UPDATE citas SET fecha = %s, hora_inicio = %s, hora_fin = %s, recordatorio_enviado = 0
            WHERE id = %s
        """, (datos.fecha, inicio.time(), fin.time(), cita['id']))

        cita = _cita_por_token(cursor, token)
        conexion.commit()
        background_tasks.add_task(push.avisar_cita_reprogramada, cita['negocio_id'], cita, antes)  # aviso al dueño
        return _respuesta_cita(cita, token)
    except IntegrityError:
        revertir_transaccion(conexion, "routers/publico.py")
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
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
