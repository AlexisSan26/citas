"""Segundo factor por administrador. La preparación no modifica el acceso actual."""
import base64
import hashlib
import json
import logging
import os
import secrets
import time

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi import HTTPException

from database import conectar_bd


def _cifrado():
    clave = os.getenv("ADMIN_TOTP_KEY", "")
    try:
        if not clave or clave in (os.getenv("SECRET_KEY"), os.getenv("COTIZACION_SECRET")):
            raise ValueError
        return Fernet(clave.encode())
    except ValueError:
        raise HTTPException(503, "Configura la clave del autenticador o usa un código de respaldo.") from None


def _huella(codigo):
    return hashlib.sha256(codigo.encode()).hexdigest()


def _paso(secreto, codigo, anterior=-1):
    totp = TOTP(secreto, 6, SHA1(), 30)
    ahora = int(time.time()) // 30
    for paso in (ahora, ahora - 1, ahora + 1):
        if paso > anterior and secrets.compare_digest(totp.generate(paso * 30), codigo.encode()):
            return paso
    return None


def preparar(user):
    cifrado = _cifrado()
    secreto = base64.b32encode(secrets.token_bytes(20)).decode()
    codigos = [secrets.token_hex(8) for _ in range(10)]
    alta = {"usuario": user.id_usuario, "version": user.token_version, "sesion": user.sesion,
            "secreto": secreto, "respaldos": [_huella(c) for c in codigos]}
    return {"secreto": secreto, "respaldos": codigos,
            "alta": cifrado.encrypt(json.dumps(alta).encode()).decode()}


def confirmar(user, alta, codigo):
    cifrado = _cifrado()
    error = HTTPException(400, "Configuración vencida o código incorrecto. Revisa el reloj del teléfono.")
    try:
        datos = json.loads(cifrado.decrypt(alta.encode(), ttl=600))
    except (InvalidToken, ValueError):
        raise error from None
    if (datos["usuario"], datos["version"], datos["sesion"]) != (user.id_usuario, user.token_version, user.sesion):
        raise error
    secreto = base64.b32decode(datos["secreto"])
    paso = _paso(secreto, codigo)
    if paso is None:
        raise error
    with conectar_bd() as db, db.cursor() as cur:
        cur.execute("UPDATE usuarios SET token_version=token_version+1 WHERE id=%s AND rol='admin' "
                    "AND activo=1 AND token_version=%s", (user.id_usuario, user.token_version))
        if cur.rowcount != 1:
            raise error
        cur.execute("""INSERT INTO factor_admin (usuario_id, secreto, ultimo_paso, respaldos)
                       VALUES (%s,%s,%s,%s) AS nuevo ON DUPLICATE KEY UPDATE
                       secreto=nuevo.secreto, ultimo_paso=nuevo.ultimo_paso, respaldos=nuevo.respaldos""",
                    (user.id_usuario, cifrado.encrypt(secreto), paso, json.dumps(datos["respaldos"])))
        db.commit()


def verificar(usuario_id, codigo):
    """Devuelve el instante autenticado o None si la cuenta aún no está inscrita."""
    with conectar_bd() as db, db.cursor(dictionary=True) as cur:
        cur.execute("SELECT * FROM factor_admin WHERE usuario_id=%s FOR UPDATE", (usuario_id,))
        fila = cur.fetchone()
        if not fila:
            return None
        respaldos = json.loads(fila["respaldos"])
        huella = _huella(codigo.strip().lower())
        if huella in respaldos:
            respaldos.remove(huella)
            cur.execute("UPDATE factor_admin SET respaldos=%s WHERE usuario_id=%s",
                        (json.dumps(respaldos), usuario_id))
            logging.getLogger("seguridad").warning("Respaldo usado operador=%s restantes=%s", usuario_id, len(respaldos))
        else:
            if len(codigo.strip()) != 6:
                raise HTTPException(401, "Credenciales inválidas")
            try:
                secreto = _cifrado().decrypt(fila["secreto"])
            except InvalidToken:
                raise HTTPException(503, "Revisa la clave del autenticador o usa un respaldo.") from None
            paso = _paso(secreto, codigo.strip(), fila["ultimo_paso"])
            if paso is None:
                raise HTTPException(401, "Credenciales inválidas")
            cur.execute("UPDATE factor_admin SET ultimo_paso=%s WHERE usuario_id=%s", (paso, usuario_id))
        db.commit()
        return int(time.time())
