"""Procesa un lote finito de eventos por stdin. Nunca reenvía líneas de log."""
import argparse
import os
import re
import sys

import requests


def clasificar(lineas):
    avisos = set()
    for linea in lineas:
        if "agotado=1" in linea or "fallos_consecutivos=" in linea:
            avisos.add("pool")
        if re.search(r"\bestado=5\d\d\b", linea):
            avisos.add("api_5xx")
            if "/agendar " in linea:
                avisos.add("reserva_fallida")
        if "operacion=volumen_reservas" in linea:
            avisos.add("volumen_reservas")
        if "Recuperación no enviada" in linea or "Error al procesar el correo de recuperación" in linea:
            avisos.add("correo")
        if linea.strip() in {"monitor=salud", "monitor=revision", "monitor=esquema"}:
            avisos.add(linea.strip().split("=")[1])
    return sorted(avisos)


def procesar(lineas, enviar=False):
    codigos = clasificar(lineas)
    if enviar and codigos:
        destino = os.environ["ALERTAS_EMAIL"]
        if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]+", destino):
            raise ValueError("Revisar ALERTAS_EMAIL")
        respuesta = requests.post("https://api.resend.com/emails", timeout=(3, 8), allow_redirects=False,
            headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"]},
            json={"from": os.environ["RESEND_FROM"], "to": [destino],
                  "subject": "Agenda Ya · Revisar operación", "text": "\n".join(codigos)})
        if not 200 <= respuesta.status_code < 300:
            raise RuntimeError("Proveedor sin confirmación")
    return codigos


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--enviar", action="store_true")
    try:
        codigos = procesar(sys.stdin, p.parse_args().enviar)
    except (requests.RequestException, KeyError, RuntimeError, ValueError):
        raise SystemExit("Aviso sin confirmar. Revisar el canal alternativo.") from None
    print(",".join(codigos) or "ok")
