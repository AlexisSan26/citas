"""Verificación de solo lectura. Una huella acredita estructura, no la fecha histórica de un DDL."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent / "db"
VERSION = 18


def migraciones():
    rutas = sorted((DB / "migraciones").glob("*.sql"))
    if [p.name[:3] for p in rutas] != [f"{i:03}" for i in range(1, VERSION + 1)]:
        raise RuntimeError("Secuencia de migraciones incompleta o versión sin actualizar")
    return {p.name: hashlib.sha256(p.read_text(encoding="utf8").encode()).hexdigest() for p in rutas}


# Sin consultar datos de clientes, contadores, estadísticas ni el nombre de la instancia.
CONSULTAS = {
    "tablas": "SELECT table_name, engine FROM information_schema.tables WHERE table_schema=DATABASE() AND table_type='BASE TABLE'",
    "columnas": """SELECT table_name, column_name, column_type, is_nullable, column_default,
                   extra, generation_expression, collation_name
                   FROM information_schema.columns WHERE table_schema=DATABASE()""",
    "indices": """SELECT table_name, index_name, non_unique, seq_in_index, column_name,
                  sub_part, collation, is_visible FROM information_schema.statistics WHERE table_schema=DATABASE()""",
    "referencias": """SELECT k.table_name, k.constraint_name, k.ordinal_position, k.column_name,
                      k.referenced_table_schema=DATABASE(), k.referenced_table_name,
                      k.referenced_column_name, r.delete_rule, r.update_rule
                      FROM information_schema.key_column_usage k JOIN information_schema.referential_constraints r
                      USING (constraint_schema, table_name, constraint_name) WHERE k.table_schema=DATABASE()""",
    "controles": """SELECT t.table_name, t.constraint_name, t.enforced, c.check_clause
                    FROM information_schema.table_constraints t JOIN information_schema.check_constraints c
                    USING (constraint_schema, constraint_name)
                    WHERE t.table_schema=DATABASE() AND t.constraint_type='CHECK'""",
}


def estructura(conexion):
    with conexion.cursor() as cur:
        datos = {}
        for nombre, consulta in CONSULTAS.items():
            cur.execute(consulta)
            datos[nombre] = sorted(cur.fetchall())
        return datos


def huella(datos):
    return hashlib.sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()


def verificar(conexion, esperada=VERSION):
    referencia = json.loads((DB / "esquemas.json").read_text())
    if migraciones() != referencia["migraciones"]:
        raise RuntimeError("El inventario SQL difiere del verificado")
    actual = huella(estructura(conexion))
    version = next((v for v, h in referencia["estructuras"].items() if h == actual), None)
    if version is None or version != f"{esperada:03}":
        raise RuntimeError(f"Esquema incompatible. Requiere {esperada:03}, detectado {version or 'desconocido'}")
    return {"entorno": os.getenv("ENV", "production"), "version": version, "sha256": actual,
            "verificado_utc": datetime.now(timezone.utc).isoformat(),
            "migraciones": dict(list(referencia["migraciones"].items())[:esperada])}


if __name__ == "__main__":
    import argparse
    from database import conectar_bd

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esperada", type=int, default=VERSION)
    parser.add_argument("--base", required=True)
    args = parser.parse_args()
    with conectar_bd() as conexion:
        if conexion.database != args.base:
            raise SystemExit("La base conectada no coincide con el destino esperado")
        print(json.dumps(verificar(conexion, args.esperada)))
