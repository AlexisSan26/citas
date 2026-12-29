"""Sonda externa opcional. Solo informa códigos de operación, nunca cuerpos ni URL."""
import argparse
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


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("--revision")
    a = p.parse_args()
    estado = comprobar(a.url, a.revision)
    print("monitor=" + estado)
    raise SystemExit(int(estado != "ok"))
