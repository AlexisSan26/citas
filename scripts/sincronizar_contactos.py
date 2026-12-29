"""Actualizar enlaces estáticos sin depender de JavaScript ni del acceso a la API."""
import argparse
from pathlib import Path
import re

from suscripciones import CONDICIONES
from contactos import (GENERAL, CORREO_VENTAS, PRIVACIDAD, SOPORTE, VENTAS, WHATSAPP_PRIVACIDAD, WHATSAPP_SOPORTE,
                       numero, validar)

WEB = Path(__file__).resolve().parents[1] / "web"


def generar(nombre, html):
    validar()
    if nombre == "index.html":
        for canal, destino in [("general", GENERAL), ("ventas", CORREO_VENTAS)]:
            html = re.sub(f'data-{canal} href="mailto:[^"]+', f'data-{canal} href="mailto:' + destino, html)
        return re.sub(r"https://wa.me/[0-9]+", "https://wa.me/" + VENTAS, html)
    if nombre == f"cuenta/condiciones-{CONDICIONES}.html":
        html = re.sub(r'mailto:[^"]+', "mailto:" + SOPORTE, html)
        return re.sub(r"https://wa.me/[0-9]+", "https://wa.me/" + WHATSAPP_SOPORTE, html)
    aviso = html
    aviso = re.sub(r"https://wa.me/[0-9]+", "https://wa.me/" + WHATSAPP_PRIVACIDAD, aviso)
    aviso = re.sub(r"\+52 \d{3} \d{3} \d{4}", numero(WHATSAPP_PRIVACIDAD), aviso)
    aviso = re.sub(r'mailto:[^"]+">[^<]+</a>', f'mailto:{PRIVACIDAD}">{PRIVACIDAD}</a>', aviso)
    return aviso


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--escribir", action="store_true")
    parser.add_argument("--exigir-privados", action="store_true")
    opciones = parser.parse_args()
    validar(opciones.exigir_privados)
    escribir = opciones.escribir
    for nombre in ("index.html", "privacidad.html", f"cuenta/condiciones-{CONDICIONES}.html"):
        ruta = WEB / nombre
        html = ruta.read_text(encoding="utf8")
        actualizado = generar(nombre, html)
        if escribir and nombre.startswith("cuenta/") and not CONDICIONES.endswith("-borrador") and actualizado != html:
            raise SystemExit("Conservar la versión aprobada y preparar una versión nueva")
        if escribir:
            ruta.write_text(actualizado, encoding="utf8")
        elif actualizado != html:
            raise SystemExit(f"Revisar contactos de {nombre}")
