"""
Superadmin (Fase 5). Solo el usuario con rol 'admin': da de alta negocios con su dueño,
los activa o desactiva, cambia su vencimiento y restablece la contraseña del dueño.
También captura los servicios, prestadores y horarios de cada negocio.
"""
import logging
import secrets
from hashlib import sha256

from fastapi import APIRouter, Depends, HTTPException
from mysql.connector import IntegrityError
from database import conectar_bd, cerrar_recursos, revertir_transaccion, es_error_bloqueo_mysql
from auth import get_current_user, pwd_context
from models import (TokenData, NegocioNuevo, NegocioActivo, NegocioVence, PasswordDueno,
                    ServicioDatos, PrestadorDatos, RangoHorario)
from helpers import _require_admin
from disponibilidad import ahora_mx
from routers import panel

router = APIRouter(prefix="/admin", dependencies=[Depends(_require_admin)])
logger = logging.getLogger(__name__)


def _existe_negocio(cursor, id_negocio: int):
    cursor.execute("SELECT id FROM negocios WHERE id = %s", (id_negocio,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="Negocio no encontrado")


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
def listar_negocios(user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT n.id, n.nombre, n.slug, n.tipo, n.whatsapp, n.activo, n.vence_el, n.plan,
                   EXISTS(SELECT 1 FROM usuarios u WHERE u.negocio_id = n.id
                          AND u.rol = 'dueno' AND u.invitacion_hash IS NOT NULL) AS invitacion_pendiente,
                   (SELECT u.email FROM usuarios u
                    WHERE u.negocio_id = n.id AND u.rol = 'dueno' ORDER BY u.id LIMIT 1) AS email
            FROM negocios n
            ORDER BY n.nombre
        """)
        hoy = ahora_mx().date()
        return [{**n, "activo": bool(n["activo"]),
                 "vencido": n["vence_el"] is not None and n["vence_el"] < hoy}
                for n in cursor.fetchall()]
    finally:
        cerrar_recursos(cursor, conexion)


class AltaManual(NegocioNuevo):
    password: None = None


@router.post("/negocios")
def crear_negocio(datos: AltaManual, user: TokenData = Depends(get_current_user)):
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
            "INSERT INTO negocios (nombre, slug, tipo, whatsapp, vence_el) VALUES (%s, %s, %s, %s, %s)",
            (datos.nombre, datos.slug, datos.tipo, datos.whatsapp, datos.vence_el)
        )
        id_negocio = cursor.lastrowid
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
def cambiar_vencimiento(id_negocio: int, datos: NegocioVence, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        _existe_negocio(cursor, id_negocio)
        # Vencimiento y plan son un único cambio lógico: nunca deben quedar desincronizados.
        cursor.execute(
            "UPDATE negocios SET vence_el = %s, plan = 'pagado' WHERE id = %s",
            (datos.vence_el, id_negocio)
        )
        conexion.commit()
        return {"mensaje": "Vencimiento actualizado"}
    except Exception as exc:
        revertir_transaccion(conexion, "routers/admin.py")
        if es_error_bloqueo_mysql(exc):
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/negocios/{id_negocio}/password")
def restablecer_password(id_negocio: int, datos: PasswordDueno, user: TokenData = Depends(get_current_user)):
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT id, invitacion_hash FROM usuarios WHERE negocio_id = %s AND rol = 'dueno' ORDER BY id LIMIT 1 FOR UPDATE",
                       (id_negocio,))
        dueno = cursor.fetchone()
        if not dueno:
            raise HTTPException(status_code=404, detail="Ese negocio no tiene dueño registrado")
        if dueno["invitacion_hash"] is not None:
            raise HTTPException(status_code=409, detail="Renueva la invitación pendiente")
        # token_version + 1 cierra las sesiones que el dueño tenga abiertas
        cursor.execute("UPDATE usuarios SET password_hash = %s, token_version = token_version + 1 WHERE id = %s",
                       (pwd_context.hash(datos.password), dueno["id"]))
        cursor.execute("DELETE FROM push_suscripciones WHERE usuario_id = %s", (dueno["id"],))
        conexion.commit()
        return {"mensaje": "Contraseña restablecida"}
    except HTTPException:
        revertir_transaccion(conexion, "routers/admin.py")
        raise
    except Exception as exc:
        # El hash, la revocación de sesiones y la limpieza de push son una sola operación.
        # Si cualquiera falla, no debe quedar un cambio parcial.
        revertir_transaccion(conexion, "routers/admin.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Bloqueo MySQL al restablecer contraseña del negocio %s", id_negocio)
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        logger.exception("Error al restablecer contraseña del negocio %s", id_negocio)
        raise HTTPException(status_code=500, detail="No se pudo restablecer la contraseña") from exc
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Servicios y prestadores de un negocio ────────────────────────────────────
# Se reutiliza la lógica del panel: el admin actúa «como el dueño» del negocio de la URL,
# así las validaciones son las mismas y no hay dos copias que mantener.
def _como_dueno(id_negocio: int, user: TokenData) -> TokenData:
    _require_admin(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        _existe_negocio(cursor, id_negocio)
    finally:
        cerrar_recursos(cursor, conexion)
    return TokenData(desde_admin=True, id_negocio=id_negocio, id_usuario=user.id_usuario, rol="dueno",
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
def guardar_horarios(id_negocio: int, prestador_id: int, rangos: list[RangoHorario],
                     user: TokenData = Depends(get_current_user)):
    resultado = panel.guardar_horarios(prestador_id, rangos, _como_dueno(id_negocio, user))
    return _resumen_conflictos(resultado)