"""Directorio público de Agenda Ya. Los destinos operativos privados solo se leen del entorno."""
import os
import re
from urllib.parse import urlsplit

VENTAS = "527718889377"
SOPORTE = "contacto@sancodex.com"
WHATSAPP_SOPORTE = VENTAS
PRIVACIDAD = "contacto@sancodex.com"
WHATSAPP_PRIVACIDAD = "527718889377"
TECNICO = SOPORTE


def correo(valor):
    if not re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", valor):
        raise ValueError("Correo de contacto inválido")
    return valor


def numero(valor):
    if not re.fullmatch(r"52[0-9]{10}", valor):
        raise ValueError("WhatsApp de contacto inválido")
    return f"+52 {valor[2:5]} {valor[5:8]} {valor[8:]}"


def asunto_push():
    valor = (os.getenv("VAPID_SUBJECT") or TECNICO).strip()
    if valor.startswith("https://"):
        url = urlsplit(valor)
        if not url.hostname or url.username is not None or url.password is not None or re.search(r"\s", valor):
            raise ValueError("Destino técnico inválido")
        return valor
    return "mailto:" + correo(valor.removeprefix("mailto:"))


def validar():
    for canal in (VENTAS, WHATSAPP_PRIVACIDAD, WHATSAPP_SOPORTE):
        numero(canal)
    for canal in (SOPORTE, PRIVACIDAD, TECNICO):
        correo(canal)
    asunto_push()
    if os.getenv("ALERTAS_EMAIL"):
        correo(os.environ["ALERTAS_EMAIL"])
