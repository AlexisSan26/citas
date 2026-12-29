"""Sonda externa opcional. Solo informa códigos de operación, nunca cuerpos ni URL."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

import requests
from esquema import VERSION


def comprobar(url, revision=None, obtener=requests.get):
    origen = urlsplit(url)
    if (origen.scheme != "https" or not origen.hostname or origen.username or origen.password
            or origen.query or origen.fragment or origen.path != "/salud"):
        raise ValueError("Usar la dirección HTTPS exacta de /salud")
    try:
        r = obtener(url, timeout=(4, 10), allow_redirects=False)
        if r.status_code == 503 and r.headers.get("X-Salud-Dependencia") == "bd":
            return "mysql"
        if r.status_code != 200 or r.json() != {"estado": "ok"}:
            return "salud"
    except (requests.RequestException, ValueError):
        return "salud"
    if revision is not None:
        if not re.fullmatch("[0-9a-f]{40}", revision) or r.headers.get("X-Revision") != revision:
            return "revision"
        for nombre in ("X-Esquema-Inicio", "X-Esquema-Requerido"):
            if r.headers.get(nombre) != f"{VERSION:03}":
                return "esquema"
    return "ok"


def observar(resultado, archivo):
    """Un archivo por sonda. Un fallo aislado no abre un incidente."""
    anterior = json.loads(archivo.read_text()) if archivo.exists() else {}
    incidente = anterior.get("incidente")
    if resultado == "ok":
        aviso = "recuperado" if incidente else "ok"
        nuevo = {}
    elif resultado in ("mysql", "salud"):
        repetido = anterior.get("ultimo") == resultado
        if repetido and incidente != resultado:
            aviso = incidente = resultado
        else:
            aviso = "continua" if incidente else "pendiente"
        nuevo = {"ultimo": resultado, "incidente": incidente}
    else:
        raise ValueError("Separar la verificación de despliegue")
    temporal = archivo.with_name(archivo.name + ".tmp")
    temporal.write_text(json.dumps(nuevo))
    temporal.replace(archivo)
    return aviso


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    modo = p.add_mutually_exclusive_group()
    modo.add_argument("--revision")
    modo.add_argument("--estado", type=Path)
    a = p.parse_args()
    estado = comprobar(a.url, a.revision)
    if a.estado:
        estado = observar(estado, a.estado)
    print("monitor=" + estado)
    raise SystemExit(int(estado not in ("ok", "pendiente", "recuperado", "continua")))
