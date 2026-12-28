"""Verificación de solo lectura. Una huella acredita estructura, no la fecha histórica de un DDL."""
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent / "db"
VERSION = 28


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


def referencia_arranque():
    return json.loads((DB / f"estructura_{VERSION:03}.json").read_text(encoding="utf8"))


def _claves(datos, grupo):
    # Agrupar todas las partes de cada clave. Una UNIQUE con una columna más
    # ya no protege la combinación original, aunque conserve el nombre.
    claves = {}
    for tabla, nombre, *partes in datos[grupo]:
        if grupo == "indices":
            no_unico, posicion, columna, prefijo, _, _ = partes
            if no_unico:
                continue
            partes = (posicion, columna, prefijo)
        claves.setdefault((tabla, nombre), []).append(tuple(partes))
    return {(tabla, tuple(sorted(filas))) for (tabla, _), filas in claves.items()}


def _columna_compatible(actual, requerida, unica):
    tipo, *atributos, cotejamiento = actual
    esperado, *minimos, original = requerida
    if atributos != minimos:
        return False
    if tipo != esperado:
        # Una ampliación de VARCHAR conserva el espacio que necesita la API.
        a, b = (re.fullmatch(r"varchar\((\d+)\)", t) for t in (tipo, esperado))
        if not a or not b or int(a[1]) < int(b[1]):
            return False
    if cotejamiento == original:
        return True
    if original != "utf8mb4_unicode_ci" or not (cotejamiento or "").startswith("utf8mb4_"):
        return False
    # En claves de texto también importa la comparación de mayúsculas y acentos.
    return not unica or (cotejamiento.endswith("_ci") and "_as_" not in cotejamiento)


def _comprobar_minimos(datos, base):
    tablas = dict(base["tablas"])
    if not tablas.items() <= dict(datos["tablas"]).items():
        raise RuntimeError("Esquema incompatible: falta una tabla requerida o cambió su motor")
    for grupo in ("indices", "referencias"):
        if not _claves(base, grupo) <= _claves(datos, grupo):
            raise RuntimeError(f"Esquema incompatible: faltan o cambiaron {grupo} requeridos")

    def controles(filas):
        return {(tabla, activo, expresion) for tabla, _, activo, expresion in filas}

    if not controles(base["controles"]) <= controles(datos["controles"]):
        raise RuntimeError("Esquema incompatible: falta o cambió una restricción CHECK")

    unicas = {(t, c) for t, _, no_unico, _, c, *_ in base["indices"] if not no_unico}
    columnas = {(t, c): resto for t, c, *resto in datos["columnas"]}
    for tabla, nombre, *requerida in base["columnas"]:
        # El directorio consulta las dos fechas indicadas. El resto de las marcas
        # de auditoría solo necesitan aceptar inserciones sin un valor explícito.
        if nombre in {"creado_en", "creada_en", "actualizado_en"} and (tabla, nombre) not in {
            ("negocios", "creado_en"), ("citas", "creada_en")
        }:
            continue
        clave = (tabla, nombre)
        actual = columnas.pop(clave, None)
        if not actual or not _columna_compatible(actual, requerida, clave in unicas):
            raise RuntimeError(f"Esquema incompatible: falta o cambió {tabla}.{nombre}")
    for (tabla, _), (_, nula, defecto, extra, expresion, _) in columnas.items():
        if (tabla in tablas and nula == "NO" and defecto is None
                and not expresion and "auto_increment" not in extra):
            raise RuntimeError(f"Esquema incompatible: nueva columna obligatoria sin valor en {tabla}")


def verificar_arranque(conexion):
    datos = estructura(conexion)
    actual = huella(datos)
    versiones = json.loads((DB / "esquemas.json").read_text())["estructuras"]
    version = next((v for v, h in versiones.items() if h == actual), None)
    if version != f"{VERSION:03}":
        _comprobar_minimos(datos, referencia_arranque())
        logging.getLogger("esquema").warning(
            "Esquema compatible con %03d pero diferente. Versión detectada %s. Revisar con el CLI.",
            VERSION, version or "desconocida")
    return {"entorno": os.getenv("ENV", "production"), "version": version, "sha256": actual,
            "verificado_utc": datetime.now(timezone.utc).isoformat()}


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
