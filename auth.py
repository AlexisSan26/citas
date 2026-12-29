import logging
import os
import secrets
import time
import factor_admin
import suscripciones
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer
import jwt
from passlib.context import CryptContext
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from google.auth.exceptions import GoogleAuthError
from slowapi import Limiter
from slowapi.middleware import _should_exempt
from limites import VentanasMySQL, huella, espera_login, fallo_login, limpiar_login
from slowapi.util import get_remote_address

from database import conectar_bd, cerrar_recursos, revertir_transaccion, es_error_bloqueo_mysql
from disponibilidad import DIAS_PANEL, TZ_MX
from contactos import VENTAS, numero
from zonas import CENTRO
from models import TokenData, LoginRequest, CambioPassword, GoogleLogin

# ─── SEGURIDAD: JWT y Bcrypt ──────────────────────────────────────────────────
def _clave_jwt() -> str:
    clave = os.getenv("SECRET_KEY", "")
    if len(clave.strip()) < 32:
        raise RuntimeError("SECRET_KEY debe contener al menos 32 caracteres.")
    return clave


SECRET_KEY = _clave_jwt()
ALGORITHM = "HS256"
ADMIN_MINUTOS = 30
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 30  # 30 días
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "795426240727-k4olrnvm3rht9effjr0ohtd6jkbfj091.apps.googleusercontent.com")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


def _crear_token(id_negocio, id_usuario: int, rol: str, token_version: int, *, mfa=None) -> str:
    ahora = datetime.now(tz=timezone.utc)
    if rol == "admin":
        expire = ahora + timedelta(minutes=ADMIN_MINUTOS)
    else:
        expire = datetime.now(tz=timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"id_negocio": id_negocio, "id_usuario": id_usuario, "rol": rol,
         "token_version": token_version, "iat": ahora, "jti": secrets.token_hex(16), "exp": expire, **({"mfa": mfa} if mfa else {})},
        SECRET_KEY, algorithm=ALGORITHM
    )


def con_plan_vencido(endpoint):
    """Excepción explícita para consultar y cancelar compromisos del dueño."""
    endpoint.con_plan_vencido = True
    return endpoint


def get_current_user(token: str = Depends(oauth2_scheme), request: Request = None) -> TokenData:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciales inválidas, token expirado o cuenta desactivada",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM],
                             options={"require": ["exp", "id_usuario", "token_version"]})
        # id_negocio es obligatorio pero puede ser null para el administrador.
        id_negocio = payload.get("id_negocio")
        id_usuario = payload["id_usuario"]
        token_version = payload["token_version"]
        if ("id_negocio" not in payload or type(payload["exp"]) is not int
                or type(id_usuario) is not int or id_usuario <= 0
                or type(token_version) is not int or token_version < 0
                or (id_negocio is not None and (type(id_negocio) is not int or id_negocio <= 0))):
            raise credentials_exception
    except (jwt.InvalidTokenError, TypeError, OverflowError):
        raise credentials_exception

    # Los JWT anteriores no traían jti. Cada emisión nueva tiene un identificador independiente.
    sesion = payload.get("jti", f"prev-{token_version}-{payload['exp']}")
    # La versión se valida directamente en MySQL en cada petición autenticada.
    # La revocación no depende de la memoria de una instancia.

    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.id, u.negocio_id, u.rol, u.token_version,
                   EXISTS (SELECT 1 FROM factor_admin f WHERE f.usuario_id=u.id) AS factor,
                   n.activo AS negocio_activo, n.vence_el, n.zona_horaria
            FROM usuarios u
            LEFT JOIN negocios n ON n.id = u.negocio_id
            WHERE u.id = %s AND u.activo = 1
              AND NOT EXISTS (SELECT 1 FROM sesiones_revocadas r WHERE r.usuario_id = u.id AND r.sesion = %s)
        """, (id_usuario, sesion))
        u = cursor.fetchone()
        if not u or u['token_version'] != token_version or u['negocio_id'] != id_negocio:
            raise credentials_exception

        if u['rol'] not in ('admin', 'dueno', 'prestador') or (u['rol'] == 'admin') != (id_negocio is None):
            raise credentials_exception

        # Una suscripción vencida tampoco debe impedir la salida.
        endpoint = request.scope["endpoint"] if request is not None else None
        saliendo = endpoint is cerrar_sesion
        if u["rol"] == "admin" and not saliendo:
            if type(payload.get("iat")) is not int or payload["exp"] - payload["iat"] > ADMIN_MINUTOS * 60:
                raise credentials_exception
        if u["rol"] == "admin" and request is not None:
            request.state.operador = id_usuario
            if u.get("factor") and not saliendo:
                mfa = payload.get("mfa")
                if type(mfa) is not int or mfa > time.time():
                    raise credentials_exception
                if request.method not in ("GET", "HEAD") and time.time() - mfa > 300:
                    raise HTTPException(401, "Vuelve a entrar con tu segundo factor para guardar cambios.")
        vencido = False
        if u['negocio_id'] is not None and not saliendo:
            if not u['negocio_activo']:
                raise credentials_exception
            hoy = datetime.now(TZ_MX).date()
            vencido = u['vence_el'] is not None and u['vence_el'] < hoy
            if vencido and not (u['rol'] == 'dueno' and getattr(endpoint, "con_plan_vencido", False)):
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail=f"Terminó tu periodo. Escríbeme por WhatsApp al {numero(VENTAS)} para continuar."
                )

        # El rol viene de la base de datos, no del token
        return TokenData(zona_horaria=u.get("zona_horaria") or CENTRO, id_negocio=id_negocio, id_usuario=id_usuario, rol=u['rol'],
                         token_version=token_version, plan_vencido=vencido, sesion=sesion, expira=payload["exp"])
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Auth Endpoint ────────────────────────────────────────────────────────────
def _ip_cliente(request: Request) -> str:
    # Usar solo la dirección que entrega ASGI. No confiar en cabeceras de proxy
    # enviadas por el cliente sin una cadena de proxies verificada.
    return get_remote_address(request)


# No usar la URL como ámbito: incluye tokens de cita e identificadores variables.
def clave_red(request: Request) -> str:
    return huella("ip:" + _ip_cliente(request)).hex()


limiter = Limiter(key_func=clave_red, key_style="endpoint", default_limits=["300/minute"],
                  storage_uri=VentanasMySQL.STORAGE_SCHEME[0] + "://")


# Las sondas deben poder diagnosticar un corte sin escribir ni abrir conexiones extra.
limite_sondas = Limiter(key_func=clave_red, key_style="endpoint", default_limits=["300/minute"],
                        storage_uri="memory://")


def limite_general(request: Request):
    # Dependencia síncrona para no bloquear el event loop con el pool de MySQL.
    # SlowAPI comprueba por separado las rutas con decorador.
    endpoint = request.scope["endpoint"]
    if limiter.enabled and not _should_exempt(limiter, endpoint):
        cuotas = limite_sondas
        cuotas._check_request_limit(request, endpoint, in_middleware=True)


# Hash falso: así verificar un email que no existe tarda lo mismo que uno que sí existe
_HASH_FALSO = "$2b$12$uc.7exRwSCTrZ21YdIgWEOd2WRWiEgLv9ewLqlTYCF6qWnRpMCQpa"


def register_auth_routes(app):
    @app.post("/login")
    @limiter.limit("10/minute")
    def login(request: Request, datos: LoginRequest):
        conexion = conectar_bd()
        cursor = None
        try:
            cursor = conexion.cursor(dictionary=True)
            cursor.execute("""
                SELECT id, negocio_id, password_hash, rol, token_version
                FROM usuarios
                WHERE email = %s AND activo = 1
            """, (datos.email.strip().lower(),))
            user = cursor.fetchone()
        finally:
            cerrar_recursos(cursor, conexion)

        identidad = f"id:{user['id']}" if user else "correo:" + datos.email.strip().casefold()
        clave = huella("login:" + identidad)
        espera = espera_login(clave)
        if espera:
            raise HTTPException(429, "Demasiados intentos. Intenta más tarde.",
                                headers={"Retry-After": str(espera)})
        mfa = None
        try:
            password_ok = pwd_context.verify(datos.password, user['password_hash'] if user else _HASH_FALSO)
            if not user or not password_ok:
                raise HTTPException(401, "Credenciales inválidas")
            if user["rol"] == "admin":
                request.state.operador = user["id"]
                mfa = factor_admin.verificar(user["id"], datos.codigo)
        except HTTPException as exc:
            if exc.status_code == 401:
                fallos = fallo_login(clave)
                if fallos >= 3 and user and user["rol"] == "admin":
                    logging.getLogger("seguridad").warning("alerta_login_admin operador=%s fallos=%s", user["id"], fallos)
            raise
        limpiar_login(clave)
        token = _crear_token(user['negocio_id'], user['id'], user['rol'], user['token_version'], mfa=mfa)
        return {"access_token": token, "token_type": "bearer", "rol": user['rol']}


def _verificar_google(credential: str) -> dict:
    """Comprueba firma, aplicación y vencimiento de la credencial. Lanza ValueError si no es válida."""
    return google_id_token.verify_oauth2_token(
        credential, google_requests.Request(), GOOGLE_CLIENT_ID, clock_skew_in_seconds=10)


def register_google_route(app):
    @app.post("/auth/google")
    @limiter.limit("10/minute")
    def login_google(request: Request, datos: GoogleLogin):
        try:
            info = _verificar_google(datos.credential)
        except ValueError:
            raise HTTPException(status_code=401, detail="No se pudo comprobar tu cuenta de Google")
        except GoogleAuthError as exc:
            logging.getLogger("auth").warning("No fue posible consultar la verificación de Google")
            raise HTTPException(status_code=503, detail="Google no está disponible temporalmente. Intenta de nuevo.",
                                headers={"Retry-After": "5"}) from exc
        email = (info.get("email") or "").strip().lower()
        sub = info.get("sub")
        if not sub or not email or info.get("email_verified") is not True:
            raise HTTPException(status_code=401, detail="No se pudo comprobar tu cuenta de Google")

        conexion = conectar_bd()
        cursor = None
        try:
            cursor = conexion.cursor(dictionary=True)
            columnas = "SELECT id, negocio_id, rol, token_version FROM usuarios WHERE activo = 1 AND rol = 'dueno' AND "
            cursor.execute(columnas + "google_sub = %s", (sub,))
            user = cursor.fetchone()
            # Primera vez: se enlaza por correo, solo si Google es el dueño de ese correo (Gmail o Workspace)
            if not user and (email.endswith("@gmail.com") or info.get("hd")):
                cursor.execute(columnas + "google_sub IS NULL AND email = %s", (email,))
                user = cursor.fetchone()
                if user:
                    # Vinculación atómica: solo la primera identidad puede reclamar una cuenta
                    # que todavía no tiene Google asociado. Evita que dos logins concurrentes
                    # con distintos sub se sobrescriban mutuamente.
                    cursor.execute(
                        "UPDATE usuarios SET google_sub = %s "
                        "WHERE id = %s AND google_sub IS NULL AND activo = 1 AND rol = 'dueno'",
                        (sub, user["id"])
                    )
                    if cursor.rowcount == 1:
                        conexion.commit()
                    else:
                        # Otra solicitud pudo ganar la carrera. Solo se permite continuar
                        # si la identidad que acaba de verificarse es la que quedó vinculada.
                        cursor.execute(columnas + "google_sub = %s", (sub,))
                        user = cursor.fetchone()
            if not user:
                raise HTTPException(status_code=404, detail="Ese correo de Google no tiene un negocio registrado")

            token = _crear_token(user['negocio_id'], user['id'], user['rol'], user['token_version'])
            return {"access_token": token, "token_type": "bearer", "rol": user['rol']}
        finally:
            cerrar_recursos(cursor, conexion)


def cerrar_sesion(user: TokenData = Depends(get_current_user)):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM sesiones_revocadas WHERE expira <= UNIX_TIMESTAMP() LIMIT 100")
        cursor.execute("""
            INSERT INTO sesiones_revocadas (usuario_id, sesion, expira) VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE expira = GREATEST(expira, %s)
        """, (user.id_usuario, user.sesion, user.expira, user.expira))
        conexion.commit()
        return {"mensaje": "Sesión cerrada"}
    except Exception:
        revertir_transaccion(conexion, "auth.py")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


def register_yo_route(app):
    app.post("/yo/salir")(cerrar_sesion)

    @app.get("/yo")
    @con_plan_vencido
    def obtener_yo(user: TokenData = Depends(get_current_user)):
        conexion = conectar_bd()
        cursor = None
        try:
            cursor = conexion.cursor(dictionary=True)
            cursor.execute("""
                SELECT u.email, n.nombre AS nombre_negocio, n.slug, n.logo_url, n.publicado
                FROM usuarios u
                LEFT JOIN negocios n ON n.id = u.negocio_id
                WHERE u.id = %s
            """, (user.id_usuario,))
            fila = cursor.fetchone()
            return {
                "email": fila["email"] if fila else "—",
                "nombre_negocio": (fila["nombre_negocio"] if fila else None) or "—",
                "slug": fila["slug"] if fila else None,
                "logo_url": fila["logo_url"] if fila else None,
                "rol": user.rol,
                "zona_horaria": user.zona_horaria,
                "plan_vencido": user.plan_vencido,
                "suscripcion": suscripciones.ficha(cursor, user.id_negocio, datetime.now(TZ_MX).date(), user.id_usuario)
                if user.rol == "dueno" and user.id_negocio else None,
                "max_dias_adelante": DIAS_PANEL,
                "publicado": bool(fila and fila["publicado"]),
            }
        finally:
            cerrar_recursos(cursor, conexion)

    @app.put("/yo/password")
    @limiter.limit("5/minute")
    def cambiar_mi_password(request: Request, datos: CambioPassword, user: TokenData = Depends(get_current_user)):
        if datos.password_actual == datos.password_nueva:
            raise HTTPException(status_code=400, detail="La contraseña nueva debe ser distinta a la actual")
        conexion = conectar_bd()
        cursor = None
        try:
            cursor = conexion.cursor(dictionary=True)
            cursor.execute(
                "SELECT password_hash FROM usuarios WHERE id = %s AND activo = 1",
                (user.id_usuario,)
            )
            fila = cursor.fetchone()
            if not fila or not pwd_context.verify(datos.password_actual, fila['password_hash']):
                raise HTTPException(status_code=400, detail="La contraseña actual es incorrecta")
            cursor.execute(
                "UPDATE usuarios SET password_hash = %s, token_version = token_version + 1 "
                "WHERE id = %s AND activo = 1 AND token_version = %s AND rol = %s AND negocio_id <=> %s",
                (pwd_context.hash(datos.password_nueva), user.id_usuario, user.token_version, user.rol, user.id_negocio)
            )
            # Una revocación o cambio concurrente invalida también esta petición.
            if cursor.rowcount != 1:
                raise HTTPException(status_code=401, detail="La sesión cambió. Vuelve a iniciar sesión.")
            nueva_version = user.token_version + 1
            # Las demás sesiones quedan cerradas, así que sus dispositivos dejan de recibir avisos.
            # El panel vuelve a registrar el dispositivo actual con el token nuevo.
            cursor.execute("DELETE FROM push_suscripciones WHERE usuario_id = %s", (user.id_usuario,))
            conexion.commit()
            if user.rol == "admin":
                return {"mensaje": "Contraseña actualizada. Vuelve a iniciar sesión."}
            nuevo_token = _crear_token(user.id_negocio, user.id_usuario, user.rol, nueva_version)
            return {"mensaje": "Contraseña actualizada", "access_token": nuevo_token}
        except HTTPException:
            revertir_transaccion(conexion, "auth.py")
            raise
        except Exception as exc:
            revertir_transaccion(conexion, "auth.py")
            if es_error_bloqueo_mysql(exc):
                logging.getLogger("auth").warning("Bloqueo MySQL al cambiar contraseña del usuario %s", user.id_usuario)
                raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
            logging.getLogger("auth").exception("Error al cambiar contraseña del usuario %s", user.id_usuario)
            raise HTTPException(status_code=500, detail="No se pudo actualizar la contraseña") from exc
        finally:
            cerrar_recursos(cursor, conexion)