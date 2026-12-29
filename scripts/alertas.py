"""Procesa un lote finito de eventos por stdin. Nunca reenvía líneas de log."""
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import time
import os
import re
import sys

import requests

from contactos import correo


def clasificar(lineas, archivo=None, certificado=None, dominio=None):
    ahora = int(time.time())
    previos = json.loads(archivo.read_text()) if archivo and archivo.exists() else {}
    umbrales = {"api_5xx": 5, "reserva_fallida": 3}
    eventos = {k: [t for t in previos.get(k, []) if ahora - 600 < t <= ahora] for k in umbrales}
    activos = {k for k in umbrales if len(eventos[k]) >= umbrales[k]}
    avisos = set()
    for linea in lineas:
        if "pool_sostenido=1" in linea or "fallos_consecutivos=" in linea:
            avisos.add("pool")
        if "alerta_login_admin " in linea:
            avisos.add("acceso_admin")
        if "respaldo=fallo" in linea or '"respaldo": "fallo"' in linea:
            avisos.add("respaldo")
        if re.search(r'"revisar_30_dias": [1-9]', linea):
            avisos.add("revisar_copias")
        if re.search(r"\bestado=5\d\d\b", linea) and "operador=" not in linea and "ruta=/salud " not in linea:
            marca = re.search(r"\binstante=(\d+)\b", linea)
            instante = int(marca[1]) if marca else ahora
            if ahora - 600 < instante <= ahora:
                eventos["api_5xx"].append(instante)
                if "/agendar " in linea or "ruta=/panel/citas " in linea and "metodo=POST" in linea:
                    eventos["reserva_fallida"].append(instante)
        if "operacion=volumen_reservas" in linea:
            avisos.add("volumen_reservas")
        if "Recuperación no enviada" in linea or "Error al procesar el correo de recuperación" in linea:
            avisos.add("correo")
        if linea.strip() in {"monitor=salud", "monitor=mysql", "monitor=recuperado", "monitor=revision", "monitor=esquema"}:
            avisos.add(linea.strip().split("=")[1])
    for categoria, limite in umbrales.items():
        if len(eventos[categoria]) >= limite and categoria not in activos:
            avisos.add(categoria)
        eventos[categoria] = sorted(eventos[categoria])[-limite:]
    hoy = datetime.fromtimestamp(ahora, timezone.utc).date()
    for categoria, vence, dias in [("certificado", certificado, 14), ("dominio", dominio, 30)]:
        if vence and (vence - hoy).days <= dias:
            avisos.add(categoria)
    if archivo:
        temp = archivo.with_name(archivo.name + ".tmp")
        temp.write_text(json.dumps(eventos))
        temp.replace(archivo)
    return sorted(avisos)


def procesar(lineas, enviar=False, **opciones):
    codigos = clasificar(lineas, **opciones)
    if enviar and codigos:
        destino = correo(os.environ["ALERTAS_EMAIL"])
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
    p.add_argument("--estado", type=Path)
    p.add_argument("--certificado", type=date.fromisoformat)
    p.add_argument("--dominio", type=date.fromisoformat)
    a = p.parse_args()
    try:
        codigos = procesar(sys.stdin, a.enviar, archivo=a.estado, certificado=a.certificado, dominio=a.dominio)
    except (OSError, requests.RequestException, KeyError, RuntimeError, ValueError):
        raise SystemExit("Aviso sin confirmar. Revisar el canal alternativo.") from None
    print(",".join(codigos) or "ok")
