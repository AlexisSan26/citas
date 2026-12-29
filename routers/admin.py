"""
Superadmin (Fase 5). Solo el usuario con rol 'admin': da de alta negocios con su dueño,
los activa o desactiva, cambia su vencimiento y gestiona invitaciones.
También captura los servicios, prestadores y horarios de cada negocio.
"""
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Literal
import secrets
from hashlib import sha256

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
import factor_admin
import suscripciones as planes
from mysql.connector import IntegrityError
from database import conectar_bd, cerrar_recursos, revertir_transaccion, es_error_bloqueo_mysql
from auth import get_current_user, pwd_context, limiter
from models import (TokenData, NegocioNuevo, NegocioActivo, NegocioVence, PasswordActual,
                    ServicioDatos, PrestadorDatos, CambioHorario)
from helpers import _require_admin
from disponibilidad import ahora_mx
from routers import panel
from zonas import Zona, ZONAS, local

router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])
logger = logging.getLogger(__name__)


def _existe_negocio(cursor, id_negocio: int):
    cursor.execute("SELECT id, zona_horaria FROM negocios WHERE id = %s", (id_negocio,))
    fila = cursor.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return fila["zona_horaria"]


def _actualizar_negocio(id_negocio: int, columna: str, valor):
    """`columna` viene siempre fija del código, nunca del cliente."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        _existe_negocio(cursor, id_negocio)
        cursor.execute(f"UPDATE negocios SET {columna} = %s WHERE id = %s", (valor, id_negocio))
        conexion.commit()
    except Exception as exc:
        revertir_transaccion(conexion, "routers/admin.py")
        if es_error_bloqueo_mysql(exc):
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.get("/negocios")
def listar_negocios(user: TokenData = Depends(get_current_user), pagina: int = Query(1, ge=1),
                    buscar: str = Query("", max_length=120), hasta: date | None = None,
                    estado: Literal["todos", "vencido", "desactivado", "prueba", "pagado",
                                    "cortesia", "invitacion", "borrador", "revision"] = "todos"):
    _require_admin(user)
    ahora = ahora_mx()
    hoy = ahora.date()
    # Cuenta en hora del centro. Historial en la fecha local de cada negocio.
    fechas = "CASE n.zona_horaria " + " ".join("WHEN %s THEN %s" for _ in ZONAS) + " END"
    limites = [v for zona in ZONAS for v in (zona, planes.sumar_meses(local(ahora, zona).date(), -24))]
    historial = f"EXISTS(SELECT 1 FROM citas c WHERE c.negocio_id=n.id AND c.fecha <= {fechas})"
    cuenta = "(n.plan IN ('prueba','pagado','cortesia') AND DATEDIFF(%s,n.vence_el)>=90)"
    revision = f"({cuenta} OR {historial})"
    filtros, args = [], []
    if buscar.strip():
        filtros.append("""(LOCATE(%s,n.nombre) OR LOCATE(%s,n.slug) OR LOCATE(%s,n.whatsapp)
            OR EXISTS (SELECT 1 FROM usuarios u WHERE u.negocio_id=n.id AND u.rol='dueno'
                       AND LOCATE(%s,u.email)))""")
        args.extend([buscar.strip()] * 4)
    if hasta:
        filtros.append("n.vence_el<=%s")
        args.append(hasta)
    if estado == "revision":
        filtros.append(revision)
        args.extend([hoy, *limites])
    elif estado == "desactivado":
        filtros.append("n.activo=0")
    elif estado == "borrador":
        filtros.append("n.publicado=0")
    elif estado == "vencido":
        filtros.append("n.activo=1 AND n.vence_el<%s")
        args.append(hoy)
    elif estado != "todos":
        filtros.append("n.activo=1 AND n.plan=%s AND (n.vence_el IS NULL OR n.vence_el>=%s)")
        args.extend([estado, hoy])
    donde = " WHERE " + " AND ".join(filtros) if filtros else ""
    tamano = 20
    with conectar_bd() as conexion, conexion.cursor(dictionary=True) as cursor:
        cursor.execute("SELECT COUNT(*) AS pendientes FROM negocios n WHERE " + revision, [hoy, *limites])
        pendientes = cursor.fetchone()["pendientes"]
        cursor.execute("SELECT COUNT(*) AS total FROM negocios n" + donde, args)
        total = cursor.fetchone()["total"]
        paginas = max(1, (total + tamano - 1) // tamano)
        pagina = min(paginas, pagina)
        # Las subconsultas se limitan a los negocios de la página. Fechas en hora del centro de México.
        cursor.execute(f"""
            SELECT n.id, n.nombre, n.slug, n.tipo, n.whatsapp, n.activo, n.vence_el, n.plan,
                   {cuenta} AS revisar_cuenta, {historial} AS revisar_historial,
                   n.publicado, n.publicado_el, r.fecha AS primera_reserva_publica,
                   n.zona_horaria, UNIX_TIMESTAMP(n.creado_en) AS alta,
                   (SELECT MIN(fecha_pago) FROM cobros WHERE negocio_id=n.id) AS primer_pago,
                   (SELECT COUNT(*) FROM prestadores WHERE negocio_id=n.id AND activo=1) AS profesionales,
                   (SELECT COUNT(*) FROM citas WHERE negocio_id=n.id) AS citas,
                   (SELECT UNIX_TIMESTAMP(MAX(creada_en))
                    FROM citas WHERE negocio_id=n.id) AS ultima_cita_creada,
                   COALESCE((SELECT nivel FROM cobros WHERE negocio_id=n.id AND aplica_el<=%s
                             ORDER BY id DESC LIMIT 1),'barberia') AS nivel,
                   (SELECT nivel FROM cobros WHERE negocio_id=n.id ORDER BY id DESC LIMIT 1) AS renovar,
                   f.lugar, f.desde AS fundador_desde, f.perdido,
                   EXISTS(SELECT 1 FROM usuarios u WHERE u.negocio_id=n.id
                          AND u.rol='dueno' AND u.invitacion_hash IS NOT NULL) AS invitacion_pendiente,
                   (SELECT u.email FROM usuarios u WHERE u.negocio_id=n.id AND u.rol='dueno'
                    ORDER BY u.id LIMIT 1) AS email
            FROM (SELECT n.* FROM negocios n """ + donde + """
                  ORDER BY n.nombre,n.id LIMIT %s OFFSET %s) n
            LEFT JOIN primeras_reservas r ON r.negocio_id=n.id
            LEFT JOIN fundadores f ON f.negocio_id=n.id
            ORDER BY n.nombre,n.id
        """, [hoy, *limites, hoy, *args, tamano, (pagina - 1) * tamano])
        filas = cursor.fetchall()
        for n in filas:
            for campo in ("alta", "ultima_cita_creada"):
                if n[campo] is not None:
                    n[campo] = datetime.fromtimestamp(int(n[campo]), ZoneInfo(n["zona_horaria"])).date()
            n["activo"] = bool(n["activo"])
            n["vencido"] = n["vence_el"] is not None and n["vence_el"] < hoy
            n["cupo"] = planes.CUPOS[n["nivel"]]
            n["fin_fundador"] = planes.fin_descuento(n, hoy)
        cursor.execute("SELECT accion, total FROM clics_portada")
        clics = {c["accion"]: c["total"] for c in cursor.fetchall()}
        cursor.execute("""
            SELECT n.tipo, COUNT(*) AS altas, SUM(n.publicado) AS publicados,
                   COUNT(r.fecha) AS con_reserva,
                   SUM(EXISTS(SELECT 1 FROM cobros WHERE negocio_id=n.id)) AS con_pago
            FROM negocios n LEFT JOIN primeras_reservas r ON r.negocio_id=n.id
            GROUP BY n.tipo ORDER BY n.tipo
        """)
        return {"revisiones": pendientes, "pagina": pagina, "paginas": paginas, "total": total, "negocios": filas,
                "clics": clics, "giros": cursor.fetchall(), "fundador_disponible": planes.fundador_disponible(cursor)}


class AltaManual(NegocioNuevo):
    zona_horaria: Zona
    password: None = None
    vence_el: None = None


@router.post("/negocios")
def crear_negocio(request: Request, datos: AltaManual, user: TokenData = Depends(get_current_user)):
    """Crea el negocio y el usuario de su dueño en una sola transacción: o los dos, o ninguno."""
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT id FROM negocios WHERE slug = %s", (datos.slug,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Esa dirección ya la usa otro negocio")
        cursor.execute("SELECT id FROM usuarios WHERE email = %s", (datos.email,))
        if cursor.fetchone():
            raise HTTPException(status_code=409, detail="Ese correo ya tiene una cuenta")
        if datos.whatsapp:
            cursor.execute("SELECT id FROM negocios WHERE whatsapp = %s", (datos.whatsapp,))
            if cursor.fetchone():
                raise HTTPException(status_code=409, detail="Ese WhatsApp ya tiene un negocio")

        cursor.execute(
            "INSERT INTO negocios (nombre, slug, tipo, whatsapp, plan, publicado, zona_horaria) VALUES (%s, %s, %s, %s, 'invitacion', 0, %s)",
            (datos.nombre, datos.slug, datos.tipo, datos.whatsapp, datos.zona_horaria)
        )
        id_negocio = cursor.lastrowid
        request.state.negocio_creado = id_negocio
        invitacion = secrets.token_urlsafe(32)
        cursor.execute("""
            INSERT INTO usuarios (negocio_id, email, password_hash, rol, activo, invitacion_hash, invitacion_vence_utc)
            VALUES (%s, %s, %s, 'dueno', 0, %s, UTC_TIMESTAMP() + INTERVAL 24 HOUR)
        """, (id_negocio, datos.email, pwd_context.hash(secrets.token_urlsafe(32)),
              sha256(invitacion.encode()).digest()))
        conexion.commit()
        return {"id": id_negocio, "slug": datos.slug, "invitacion": invitacion}
    except IntegrityError:   # dos altas iguales al mismo tiempo
        revertir_transaccion(conexion, "routers/admin.py")
        raise HTTPException(status_code=409, detail="Esa dirección, correo o WhatsApp ya están en uso")
    except Exception as exc:
        revertir_transaccion(conexion, "routers/admin.py")
        if es_error_bloqueo_mysql(exc):
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/negocios/{id_negocio}/invitacion")
def renovar_invitacion(id_negocio: int, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        invitacion = secrets.token_urlsafe(32)
        cursor.execute("""
            UPDATE usuarios SET invitacion_hash=%s, invitacion_vence_utc=UTC_TIMESTAMP() + INTERVAL 24 HOUR
            WHERE negocio_id=%s AND rol='dueno' AND activo=0 AND invitacion_hash IS NOT NULL
        """, (sha256(invitacion.encode()).digest(), id_negocio))
        if cursor.rowcount != 1:
            raise HTTPException(status_code=409, detail="No hay una invitación pendiente")
        conexion.commit()
        return {"invitacion": invitacion}
    except Exception:
        revertir_transaccion(conexion, "routers/admin.py")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/negocios/{id_negocio}/activo")
def cambiar_activo(id_negocio: int, datos: NegocioActivo, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    _actualizar_negocio(id_negocio, "activo", int(datos.activo))
    return {"mensaje": "Negocio activado" if datos.activo else "Negocio desactivado"}


@router.put("/negocios/{id_negocio}/vence")
def dar_cortesia(id_negocio: int, datos: NegocioVence, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        negocio = planes.negocio_para_cobro(cursor, id_negocio)
        hoy = ahora_mx().date()
        if datos.vence_el < hoy or (negocio["vence_el"] and datos.vence_el < negocio["vence_el"]):
            raise HTTPException(409, "La cortesía no puede recortar el periodo vigente ni terminar en el pasado.")
        if negocio["plan"] == "pagado" and negocio["vence_el"] >= hoy:
            raise HTTPException(409, "Ya hay un periodo pagado vigente.")
        if negocio["fundador_desde"] and not planes.fin_descuento(negocio, hoy):
            cursor.execute("UPDATE fundadores SET perdido=1 WHERE negocio_id=%s", (id_negocio,))
        cursor.execute("UPDATE negocios SET vence_el=%s, plan='cortesia' WHERE id=%s",
                       (datos.vence_el, id_negocio))
        conexion.commit()
        return {"mensaje": "Cortesía registrada sin cobro"}
    except Exception:
        revertir_transaccion(conexion, "cortesia")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/negocios/{id_negocio}/cotizar-cobro")
def cotizar_cobro(id_negocio: int, datos: planes.Mensualidades, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    with conectar_bd() as conexion, conexion.cursor(dictionary=True) as cursor:
        negocio = planes.negocio_para_cobro(cursor, id_negocio)
        return planes.cotizar(cursor, negocio, datos, ahora_mx().date())


@router.post("/negocios/{id_negocio}/cobros")
def cobrar(id_negocio: int, datos: planes.Cobro, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        negocio = planes.negocio_para_cobro(cursor, id_negocio)
        recibo = planes.registrar_cobro(cursor, negocio, datos, user.id_usuario, ahora_mx().date())
        conexion.commit()
        return recibo
    except IntegrityError as exc:
        revertir_transaccion(conexion, "cobro")
        if exc.errno == 1062:
            raise HTTPException(409, "La referencia o el lugar ya se registró. Consulta los recibos.") from exc
        raise
    except Exception:
        revertir_transaccion(conexion, "cobro")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.get("/negocios/{id_negocio}/cobros")
def recibos(id_negocio: int, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    with conectar_bd() as conexion, conexion.cursor(dictionary=True) as cursor:
        cursor.execute("""
            SELECT id AS recibo, referencia, importe, nivel, meses, desde, hasta, fecha_pago, operador_id, aplica_el,
                   metodo, oferta_version, folio_aceptacion, verificado_utc, 'Recibo interno. No es CFDI.' AS leyenda
            FROM cobros WHERE negocio_id=%s ORDER BY id DESC LIMIT 20
        """, (id_negocio,))
        return cursor.fetchall()


class Preparacion(BaseModel):
    password: PasswordActual


class Confirmacion(BaseModel):
    alta: str = Field(max_length=4096)
    codigo: str = Field(pattern=r"^[0-9]{6}$")
    guardados: bool


@router.post("/factor/preparar")
@limiter.limit("5/minute")
def preparar_factor(request: Request, datos: Preparacion, user: TokenData = Depends(get_current_user)):
    with conectar_bd() as db, db.cursor() as cur:
        cur.execute("SELECT password_hash FROM usuarios WHERE id=%s AND rol='admin' AND activo=1", (user.id_usuario,))
        fila = cur.fetchone()
    if not fila or not pwd_context.verify(datos.password, fila[0]):
        raise HTTPException(403, "Contraseña incorrecta")
    return factor_admin.preparar(user)


@router.post("/factor/confirmar")
@limiter.limit("5/minute")
def confirmar_factor(request: Request, datos: Confirmacion, user: TokenData = Depends(get_current_user)):
    if not datos.guardados:
        raise HTTPException(400, "Guarda los códigos de respaldo antes de continuar.")
    factor_admin.confirmar(user, datos.alta, datos.codigo)
    return {"mensaje": "Segundo factor activo. Inicia sesión con el siguiente código de la aplicación."}


# ─── Servicios y prestadores de un negocio ────────────────────────────────────
# Se reutiliza la lógica del panel: el admin actúa «como el dueño» del negocio de la URL,
# así las validaciones son las mismas y no hay dos copias que mantener.
def _como_dueno(id_negocio: int, user: TokenData) -> TokenData:
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        zona = _existe_negocio(cursor, id_negocio)
    finally:
        cerrar_recursos(cursor, conexion)
    return TokenData(zona_horaria=zona, desde_admin=True, id_negocio=id_negocio, id_usuario=user.id_usuario, rol="dueno",
                     token_version=user.token_version)


@router.get("/negocios/{id_negocio}/catalogo")
def ver_catalogo(id_negocio: int, user: TokenData = Depends(get_current_user)):
    dueno = _como_dueno(id_negocio, user)
    return {"servicios": panel.listar_servicios(dueno), "prestadores": panel.listar_prestadores(dueno)}


@router.post("/negocios/{id_negocio}/servicios")
def crear_servicio(id_negocio: int, datos: ServicioDatos, user: TokenData = Depends(get_current_user)):
    return panel.crear_servicio(datos, _como_dueno(id_negocio, user))


@router.put("/negocios/{id_negocio}/servicios/{id_servicio}")
def actualizar_servicio(id_negocio: int, id_servicio: int, datos: ServicioDatos,
                        user: TokenData = Depends(get_current_user)):
    return panel.actualizar_servicio(id_servicio, datos, _como_dueno(id_negocio, user))


@router.post("/negocios/{id_negocio}/prestadores")
def crear_prestador(id_negocio: int, datos: PrestadorDatos, user: TokenData = Depends(get_current_user)):
    return panel.crear_prestador(datos, _como_dueno(id_negocio, user))


def _resumen_conflictos(resultado: dict) -> dict:
    # Los datos de clientes y los enlaces de gestión se reservan al dueño.
    return {"mensaje": resultado["mensaje"], "cantidad_conflictos": len(resultado["citas_en_conflicto"])}


@router.put("/negocios/{id_negocio}/prestadores/{prestador_id}")
def actualizar_prestador(id_negocio: int, prestador_id: int, datos: PrestadorDatos,
                         user: TokenData = Depends(get_current_user)):
    resultado = panel.actualizar_prestador(prestador_id, datos, _como_dueno(id_negocio, user))
    return _resumen_conflictos(resultado)


@router.get("/negocios/{id_negocio}/prestadores/{prestador_id}/horarios")
def ver_horarios(id_negocio: int, prestador_id: int, user: TokenData = Depends(get_current_user)):
    return panel.ver_horarios(prestador_id, _como_dueno(id_negocio, user))


@router.put("/negocios/{id_negocio}/prestadores/{prestador_id}/horarios")
def guardar_horarios(id_negocio: int, prestador_id: int, cambio: CambioHorario,
                     user: TokenData = Depends(get_current_user)):
    resultado = panel.guardar_horarios(prestador_id, cambio, _como_dueno(id_negocio, user))
    return _resumen_conflictos(resultado)