"""Cotizaciones temporales firmadas para reservar con precio y duración verificables.

El token no sustituye la validación de negocio/servicio ni los bloqueos transaccionales:
la reserva debe volver a consultar los importes y extras vigentes en MySQL.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any


class CotizacionInvalida(ValueError):
    pass


def _secreto() -> bytes:
    secreto = os.getenv("COTIZACION_SECRET", "")
    if len(secreto.strip()) < 32 or secreto.strip() == os.getenv("SECRET_KEY", "").strip():
        raise CotizacionInvalida("La cotización segura no está configurada")
    return secreto.encode("utf-8")


def validar_configuracion_cotizaciones() -> None:
    try:
        _secreto()
    except CotizacionInvalida:
        raise RuntimeError(
            "COTIZACION_SECRET debe tener al menos 32 caracteres y ser distinta de SECRET_KEY"
        ) from None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def crear_cotizacion(datos: dict[str, Any], ttl_segundos: int = 1800) -> str:
    """Firma los datos de una cotización con expiración máxima de 30 minutos."""
    if not 1 <= ttl_segundos <= 1800:
        raise ValueError("La vigencia debe ser de 1 a 1800 segundos")
    payload = dict(datos)
    payload["exp"] = int(time.time()) + ttl_segundos
    cuerpo = _b64(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8"))
    firma = hmac.new(_secreto(), cuerpo.encode("ascii"), hashlib.sha256).digest()
    return cuerpo + "." + _b64(firma)


def leer_cotizacion(token: str) -> dict[str, Any]:
    """Verifica firma, estructura y expiración. Rechaza tokens manipulados."""
    try:
        if not isinstance(token, str) or len(token) > 8192 or token.count(".") != 1:
            raise ValueError
        cuerpo, firma = token.split(".", 1)
        esperada = hmac.new(_secreto(), cuerpo.encode("ascii"), hashlib.sha256).digest()
        recibida = _unb64(firma)
        if not hmac.compare_digest(esperada, recibida):
            raise ValueError
        datos = json.loads(_unb64(cuerpo))
        if not isinstance(datos, dict) or not isinstance(datos.get("exp"), int):
            raise ValueError
        if datos["exp"] <= int(time.time()):
            raise ValueError
        return datos
    except CotizacionInvalida:
        raise
    except Exception as exc:
        raise CotizacionInvalida("La cotización no es válida o ya venció") from exc
