"""Línea base de secretos. Nunca mostrar valores, fragmentos ni huellas en el log."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys


def firmas(resultados):
    return Counter((ruta, caso["type"], caso["hashed_secret"])
                   for ruta, casos in resultados.items() for caso in casos)


def comprobar(resultados, base):
    nuevos = firmas(resultados) - Counter(tuple(firma) for firma in base)
    if nuevos:
        for ruta, tipo, _ in nuevos:
            print(f"Revisar posible secreto en {ruta} ({tipo})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Solo archivos versionados. El inventario de hashes y las librerías tienen verificación propia.
    revision = subprocess.run(["detect-secrets", "scan", "--no-verify", "--exclude-files",
                               r"^(web/vendor/|db/esquemas\.json$|tests/secretos\.json$)"], capture_output=True)
    if revision.returncode:
        sys.exit("No se pudo completar la revisión de secretos.")
    sys.exit(comprobar(json.loads(revision.stdout)["results"],
                       json.loads(Path("tests/secretos.json").read_text())))
