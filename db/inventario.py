"""Regenerar la lista compartida de las guías con python -m db.inventario."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "docs" / "migraciones.md"


def inventario():
    archivos = sorted((RAIZ / "db" / "migraciones").glob("*.sql"))
    return ("# Migraciones de Agenda Ya en orden de aplicación\n\n"
            "Listado generado con `python -m db.inventario`. "
            "Primero consulta la [secuencia por entorno](base-de-datos.md#instalación-y-actualización).\n\n"
            + "".join(f"- [{p.name}](../db/migraciones/{p.name})\n" for p in archivos))


if __name__ == "__main__":
    DESTINO.write_text(inventario(), encoding="utf8")
