"""Verificación de reservas públicas y señal de volumen para el dueño."""
import os

import requests
from fastapi import HTTPException

from limites import huella


def clave_publica():
    if os.getenv("TURNSTILE_SECRET_KEY", "").strip():
        return os.getenv("TURNSTILE_SITE_KEY", "").strip() or None


def verificar(token):
    if not clave_publica():
        return
    rechazo = HTTPException(403, "Repite la verificación para reservar.",
                            headers={"X-Codigo-Reserva": "VERIFICACION"})
    if not token:
        raise rechazo
    try:
        r = requests.post("https://challenges.cloudflare.com/turnstile/v0/siteverify",
                          data={"secret": os.environ["TURNSTILE_SECRET_KEY"].strip(), "response": token},
                          allow_redirects=False, timeout=(3, 5))
        if r.status_code != 200:
            raise ValueError
        datos = r.json()
        if not isinstance(datos, dict):
            raise ValueError
    except (requests.RequestException, ValueError):
        raise HTTPException(503, "Verificación temporalmente indisponible.",
                            headers={"Retry-After": "5", "X-Codigo-Reserva": "VERIFICACION"}) from None
    host = os.getenv("TURNSTILE_HOSTNAME", "").strip() or "citas.sancodex.com"
    if datos.get("success") is not True or datos.get("hostname") != host or datos.get("action") != "reservar":
        raise rechazo


def _grupo(negocio):
    return huella(f"volumen:{negocio}")[:16]


def registrar(cursor, negocio, cita):
    # Una marca por alta pública confirmada en la misma transacción. La limpieza
    # de 023 expira las marcas. El prefijo permite leer solo un negocio por PK.
    clave = _grupo(negocio) + huella(f"reserva:{cita}")[:16]
    cursor.execute("INSERT INTO limites_acceso (clave,cantidad,vence) VALUES (%s,1,UNIX_TIMESTAMP()+86400)", (clave,))


def alerta(cursor, negocio):
    try:
        umbral = int(os.getenv("RESERVAS_UMBRAL", "5"))
    except ValueError:
        umbral = 5
    grupo = _grupo(negocio)
    # Ventana móvil, incluso entre dos horas o días. Conservar el pico para
    # quien abre la agenda más tarde, sin registrar números o nombres.
    cursor.execute("""
        SELECT MAX(total) AS pico FROM (
            SELECT COUNT(*) OVER (ORDER BY vence RANGE BETWEEN 600 PRECEDING AND CURRENT ROW) AS total
            FROM limites_acceso WHERE clave BETWEEN %s AND %s AND vence > UNIX_TIMESTAMP()
        ) recientes
    """, (grupo + bytes(16), grupo + b"\xff" * 16))
    pico = cursor.fetchone()["pico"] or 0
    return pico if pico >= (umbral if umbral > 0 else 5) else 0
