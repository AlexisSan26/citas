"""Recuperación de dueños activos mediante el buzón registrado."""
import logging
import os
import re
import secrets
from hashlib import sha256

import requests
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field

from auth import limiter, pwd_context
from database import conectar_bd, cerrar_recursos, revertir_transaccion
from models import PasswordDueno

router = APIRouter(prefix="/auth")
logger = logging.getLogger(__name__)


class Solicitud(BaseModel):
    email: str = Field(min_length=3, max_length=150)


class Restablecer(PasswordDueno):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


def _enviar(email, clave, remitente, origen):
    try:
        with conectar_bd() as db, db.cursor(dictionary=True) as cur:
            cur.execute("SELECT id, email, token_version FROM usuarios "
                        "WHERE email=%s AND activo=1 AND rol='dueno' FOR UPDATE", (email,))
            usuario = cur.fetchone()
            if not usuario:
                return
            token = secrets.token_urlsafe(32)
            cur.execute("""
                INSERT INTO recuperacion_dueno (usuario_id, huella, version_sesion, vence_utc)
                VALUES (%s, %s, %s, UTC_TIMESTAMP() + INTERVAL 15 MINUTE) AS nueva
                ON DUPLICATE KEY UPDATE huella=nueva.huella, version_sesion=nueva.version_sesion,
                                        vence_utc=nueva.vence_utc
            """, (usuario["id"], sha256(token.encode()).digest(), usuario["token_version"]))
            db.commit()
        enlace = f"{origen}/cuenta/recuperar.html#token={token}"
        respuesta = requests.post("https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {clave}"},
            json={"from": remitente, "to": [usuario["email"]], "subject": "Recupera tu acceso a Agenda Ya",
                  "text": f"Para cambiar tu contraseña en los próximos 15 minutos, abre este enlace de un solo uso:\n{enlace}\n"
                          "Si no lo solicitaste, ignora este mensaje."},
            timeout=(3, 8), allow_redirects=False)
        if not 200 <= respuesta.status_code < 300:
            logger.warning("Recuperación no enviada, estado del proveedor=%s", respuesta.status_code)
    except Exception:
        # No registrar el cuerpo del mensaje, el destinatario ni la respuesta de Resend.
        logger.error("Error al procesar el correo de recuperación")


@router.post("/recuperar", status_code=202)
@limiter.limit("5/minute")
def solicitar(request: Request, datos: Solicitud, background_tasks: BackgroundTasks):
    clave = os.getenv("RESEND_API_KEY", "").strip()
    remitente = os.getenv("RESEND_FROM", "").strip()
    origen = os.getenv("RECUPERACION_ORIGEN", "").rstrip("/")
    if not clave or not remitente or not re.fullmatch(r"https://[a-zA-Z0-9.-]+", origen):
        raise HTTPException(503, "La recuperación por correo aún no está disponible.")
    background_tasks.add_task(_enviar, datos.email.strip().lower(), clave, remitente, origen)
    return {"mensaje": "Si hay una cuenta activa de dueño con ese correo, recibirás un enlace en unos minutos."}


@router.post("/restablecer")
@limiter.limit("10/minute")
def restablecer(request: Request, datos: Restablecer):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            UPDATE usuarios u JOIN recuperacion_dueno r ON r.usuario_id=u.id
            SET u.password_hash=%s, u.token_version=u.token_version+1
            WHERE r.huella=%s AND r.vence_utc>UTC_TIMESTAMP() AND r.version_sesion=u.token_version
              AND u.activo=1 AND u.rol='dueno'
        """, (pwd_context.hash(datos.password), sha256(datos.token.encode()).digest()))
        if cursor.rowcount != 1:
            raise HTTPException(410, "El enlace venció o ya se usó. Solicita otro.")
        cursor.execute("SELECT usuario_id FROM recuperacion_dueno WHERE huella=%s", (sha256(datos.token.encode()).digest(),))
        usuario = cursor.fetchone()[0]
        cursor.execute("DELETE FROM push_suscripciones WHERE usuario_id=%s", (usuario,))
        cursor.execute("DELETE FROM recuperacion_dueno WHERE usuario_id=%s", (usuario,))
        conexion.commit()
        return {"mensaje": "Contraseña guardada. Vuelve a iniciar sesión."}
    except HTTPException:
        revertir_transaccion(conexion, "recuperacion")
        raise
    except Exception:
        revertir_transaccion(conexion, "recuperacion")
        raise HTTPException(500, "No pudimos confirmar el cambio. Comprueba tu acceso.") from None
    finally:
        cerrar_recursos(cursor, conexion)
