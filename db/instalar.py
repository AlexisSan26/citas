"""Instalación limpia en una base previamente creada y seleccionada."""
import argparse
import json
from esquema import DB, migraciones, verificar


def validar_destino(conexion, base):
    if not base or conexion.database != base:
        raise RuntimeError("La conexión no coincide con el destino esperado")
    with conexion.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()")
        if cur.fetchone()[0]:
            raise RuntimeError("La base debe estar vacía. Revisar el estado antes de continuar.")


def instalar(base):
    from database import conectar_bd

    archivos = migraciones()
    if archivos != json.loads((DB / "esquemas.json").read_text())["migraciones"]:
        raise RuntimeError("La lista de migraciones cambió")
    with conectar_bd() as conexion:
        validar_destino(conexion, base)
    rutas = [DB / "fase1_citas.sql", *(DB / "migraciones" / nombre for nombre in archivos)]
    for numero, ruta in enumerate(rutas):
        # Una sesión por archivo aísla los SET de las migraciones anteriores.
        with conectar_bd() as conexion:
            if conexion.database != base:
                raise RuntimeError("Cambió la base de destino")
            with conexion.cursor() as cur:
                cur.execute(ruta.read_text(encoding="utf8"))
                for _, filas in cur.fetchsets():
                    if filas:
                        raise RuntimeError(f"Revisar la prevalidación de {ruta.name}")
            conexion.commit()
            if numero >= 14:
                print(json.dumps(verificar(conexion, numero)))
    with conectar_bd() as conexion, conexion.cursor() as cur:
        cur.execute("SELECT (SELECT COUNT(*) FROM negocios), (SELECT COUNT(*) FROM usuarios)")
        if cur.fetchone() != (0, 0):
            raise RuntimeError("La instalación contiene datos inesperados")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    instalar(parser.parse_args().base)
