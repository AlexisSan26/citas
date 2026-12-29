"""El dueño crea su negocio solo, con Google, con 15 días de prueba."""
import secrets
from hashlib import sha256
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Depends
from mysql.connector import IntegrityError
from pydantic import BaseModel, Field, ValidationError

import auth
import suscripciones
from zonas import Zona
from database import conectar_bd, cerrar_recursos, revertir_transaccion, es_error_bloqueo_mysql
from models import NegocioNuevo, PasswordNueva

router = APIRouter()
AVISO_VERSION = "2026-12-29-borrador"

SERVICIOS = {"barberia": [("Corte", 120, 30), ("Corte y barba", 180, 60)],
             "unas": [("Manicura", 180, 60), ("Uñas acrílicas", 350, 120)],
             "otro": [("Servicio", 100, 30)]}


class Condiciones(BaseModel):
    confirma_condiciones: bool = Field(strict=True)
    condiciones_version: str = Field(max_length=32)


def validar_condiciones(datos):
    if not datos.confirma_condiciones:
        raise HTTPException(400, "Revisa y confirma las condiciones por separado.")
    if datos.condiciones_version != suscripciones.CONDICIONES:
        raise HTTPException(409, "Las condiciones cambiaron. Recarga y revisa la versión actual.")


def guardar_condiciones(cursor, usuario, origen):
    version = suscripciones.CONDICIONES
    accion = "lectura" if version.endswith("-borrador") else "aceptacion"
    cursor.execute("""INSERT INTO condiciones_usuario (usuario_id, version, accion, origen, fecha_utc)
                      VALUES (%s,%s,%s,%s,UTC_TIMESTAMP())""", (usuario, version, accion, origen))


@router.post("/yo/condiciones")
@auth.con_plan_vencido
def confirmar_condiciones(datos: Condiciones, user=Depends(auth.get_current_user)):
    if user.rol != "dueno":
        raise HTTPException(403, "Solo el dueño puede confirmar las condiciones.")
    validar_condiciones(datos)
    with conectar_bd() as con, con.cursor() as cursor:
        cursor.execute("SELECT id FROM usuarios WHERE id=%s AND negocio_id=%s AND activo=1 FOR UPDATE",
                       (user.id_usuario, user.id_negocio))
        if not cursor.fetchone():
            raise HTTPException(403, "Sesión vencida")
        if suscripciones.faltan_condiciones(cursor, user.id_negocio, user.id_usuario):
            guardar_condiciones(cursor, user.id_usuario, "panel")
            con.commit()
        return {"mensaje": "Sin condiciones pendientes"}


class Registro(Condiciones):
    zona_horaria: Zona
    credential: str = Field(min_length=20, max_length=4096)
    acepta_privacidad: bool = Field(strict=True)
    aviso_version: str = Field(max_length=32)
    nombre: str = Field(max_length=120)
    slug: str = Field(max_length=60)
    tipo: str = Field(default="barberia", max_length=20)
    whatsapp: str = Field(min_length=10, max_length=20)
    repetir_whatsapp: str = Field(min_length=10, max_length=20)
    web: str = Field(default="", max_length=200)   # campo trampa: una persona no lo ve


@router.post("/auth/google/registro")
@auth.limiter.limit("5/day")
def registrar(request: Request, datos: Registro):
    if not datos.acepta_privacidad:
        raise HTTPException(status_code=400, detail="Confirma que leíste la información de privacidad.")
    if datos.aviso_version != AVISO_VERSION:
        raise HTTPException(status_code=409, detail="El aviso cambió. Recarga y lee la versión actual.")
    validar_condiciones(datos)
    if datos.web:
        raise HTTPException(status_code=400, detail="No se pudo crear el negocio")
    try:
        info = auth._verificar_google(datos.credential)
    except ValueError:
        raise HTTPException(status_code=401, detail="Tu sesión de Google venció. Vuelve a entrar.")
    except auth.GoogleAuthError as exc:
        raise HTTPException(status_code=503, detail="Google no está disponible temporalmente. Intenta de nuevo.",
                            headers={"Retry-After": "5"}) from exc
    email = (info.get("email") or "").strip().lower()
    propio = email.endswith("@gmail.com") or info.get("hd")
    if not info.get("sub") or info.get("email_verified") is not True or not propio:
        raise HTTPException(status_code=401, detail="Usa una cuenta de Gmail")
    try:
        n = NegocioNuevo(nombre=datos.nombre, slug=datos.slug, tipo=datos.tipo, whatsapp=datos.whatsapp,
                         email=email, repetir_whatsapp=datos.repetir_whatsapp, password=secrets.token_urlsafe(32))
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=e.errors()[0]["msg"].replace("Value error, ", ""))

    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True, buffered=True)
        for sql, valor, mensaje in (
                ("SELECT id FROM negocios WHERE slug = %s", n.slug, "Esa dirección ya la usa otro negocio"),
                ("SELECT id FROM negocios WHERE whatsapp = %s", n.whatsapp, "Ese WhatsApp ya tiene un negocio"),
                ("SELECT id FROM usuarios WHERE email = %s", email, "Ese correo ya tiene una cuenta")):
            cursor.execute(sql, (valor,))
            if cursor.fetchone():
                raise HTTPException(status_code=409, detail=mensaje)

        def insertar(sql, params):
            cursor.execute(sql, params)
            return cursor.lastrowid

        vence = datetime.now(auth.TZ_MX).date() + timedelta(days=14)
        negocio = insertar("INSERT INTO negocios (nombre, slug, tipo, whatsapp, vence_el, plan, publicado, zona_horaria) "
                           "VALUES (%s, %s, %s, %s, %s, 'prueba', 0, %s)", (n.nombre, n.slug, n.tipo, n.whatsapp, vence, datos.zona_horaria))
        usuario = insertar("INSERT INTO usuarios (negocio_id, email, password_hash, google_sub, rol, "
                           "aviso_version, aviso_aceptado_utc) VALUES (%s, %s, %s, %s, 'dueno', %s, UTC_TIMESTAMP())",
                           (negocio, email, auth.pwd_context.hash(n.password), info["sub"], AVISO_VERSION))
        guardar_condiciones(cursor, usuario, "registro")
        nombre = (info.get("given_name") or n.nombre)[:60]
        prestador = insertar("INSERT INTO prestadores (negocio_id, nombre) VALUES (%s, %s)", (negocio, nombre))
        for servicio, precio, minutos in SERVICIOS[n.tipo]:
            sid = insertar("INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES (%s, %s, %s, %s)",
                           (negocio, servicio, precio, minutos))
            insertar("INSERT INTO prestador_servicios (negocio_id, prestador_id, servicio_id) VALUES (%s, %s, %s)", (negocio, prestador, sid))
        for dia in range(6):   # 0 = lunes ... 5 = sábado
            insertar("INSERT INTO horarios (prestador_id, dia_semana, hora_inicio, hora_fin) "
                     "VALUES (%s, %s, '10:00', '19:00')", (prestador, dia))
        conexion.commit()
        return {"access_token": auth._crear_token(negocio, usuario, "dueno", 0), "token_type": "bearer"}
    except IntegrityError:
        revertir_transaccion(conexion, "routers/registro.py")
        raise HTTPException(status_code=409, detail="Esa dirección, correo o WhatsApp ya están en uso")
    except Exception as exc:
        revertir_transaccion(conexion, "routers/registro.py")
        if es_error_bloqueo_mysql(exc):
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        raise
    finally:
        cerrar_recursos(cursor, conexion)

class Activacion(Condiciones):
    invitacion: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    password: PasswordNueva
    acepta_privacidad: bool = Field(strict=True)
    aviso_version: str = Field(max_length=32)


@router.post("/auth/activar")
@auth.limiter.limit("10/minute")
def activar_dueno(request: Request, datos: Activacion):
    if not datos.acepta_privacidad or datos.aviso_version != AVISO_VERSION:
        raise HTTPException(status_code=400, detail="Revisa la información de privacidad y confirma su lectura.")
    validar_condiciones(datos)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        huella = sha256(datos.invitacion.encode()).digest()
        error = HTTPException(status_code=410, detail="Invitación vencida o utilizada. Solicita otra al administrador.")
        cursor.execute("""
            SELECT id, negocio_id FROM usuarios WHERE invitacion_hash=%s AND invitacion_vence_utc > UTC_TIMESTAMP()
            AND activo=0 AND rol='dueno' FOR UPDATE
        """, (huella,))
        fila = cursor.fetchone()
        if not fila:
            raise error
        cursor.execute("""
            UPDATE usuarios SET password_hash=%s, activo=1, invitacion_hash=NULL, invitacion_vence_utc=NULL,
                aviso_version=%s, aviso_aceptado_utc=UTC_TIMESTAMP(), token_version=token_version+1
            WHERE id=%s AND invitacion_hash=%s AND invitacion_vence_utc > UTC_TIMESTAMP()
        """, (auth.pwd_context.hash(datos.password), AVISO_VERSION, fila[0], huella))
        if cursor.rowcount != 1:
            raise error
        guardar_condiciones(cursor, fila[0], "invitacion")
        cursor.execute("UPDATE negocios SET plan='prueba', vence_el=%s WHERE id=%s AND plan='invitacion'",
                       (datetime.now(auth.TZ_MX).date() + timedelta(days=14), fila[1]))
        conexion.commit()
        return {"mensaje": "Cuenta activada"}
    except Exception:
        revertir_transaccion(conexion, "routers/registro.py")
        raise
    finally:
        cerrar_recursos(cursor, conexion)
