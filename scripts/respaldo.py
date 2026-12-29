"""Copia de un único esquema. Restauración solo a una base de recuperación vacía."""
import argparse
from base64 import b64encode, b64decode
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
import mysql.connector

import esquema

# Orden de dependencias. Cualquier tabla nueva exige revisar este inventario.
TABLAS = """negocios usuarios prestadores servicios prestador_servicios horarios bloqueos
citas imagenes push_suscripciones telefonos_bloqueados servicio_extras cita_extras
sesiones_revocadas movimientos_cita intentos_reserva recuperacion_dueno factor_admin
limites_acceso cobros fundadores clics_portada primeras_reservas""".split()


def tablas(datos):
    # 028 y 029 permanecen disponibles para el ensayo previo a migrar.
    return TABLAS + (["condiciones_usuario"] if "condiciones_usuario" in dict(datos["tablas"]) else [])


def inventario(con):
    datos = esquema.estructura(con)
    if dict(datos["tablas"]) != dict.fromkeys(tablas(datos), "InnoDB"):
        raise ValueError("La base no corresponde al inventario de Agenda Ya")
    with con.cursor() as cur:
        cur.execute("SELECT @@foreign_key_checks, @@unique_checks")
        if cur.fetchone() != (1, 1):
            raise ValueError("Comprobaciones de integridad desactivadas")
    return datos


def campos(datos, tabla):
    return [c for t, c, _, _, _, _, expresion, _ in datos["columnas"] if t == tabla and not expresion]


def filas(con, datos, tabla):
    claves = [c for t, k, _, _, c, *_ in datos["indices"] if t == tabla and k == "PRIMARY"]
    orden = ("padre_id IS NOT NULL," if tabla == "servicios" else "") + ",".join(claves)
    with con.cursor(raw=True) as cur:
        cur.execute(f"SELECT {','.join(campos(datos, tabla))} FROM {tabla} ORDER BY {orden}")
        for fila in cur:
            yield [None if x is None else b64encode(x).decode() for x in fila]


def copiar(con, archivo, clave):
    cifrado = Fernet(clave)
    lote = uuid4().hex
    ahora = int(time.time())
    con.start_transaction(isolation_level="REPEATABLE READ", consistent_snapshot=True, readonly=True)
    temporal = archivo.with_suffix("." + lote + ".parcial")
    try:
        datos = inventario(con)
        with temporal.open("xb") as salida:
            def escribir(i, valor):
                salida.write(cifrado.encrypt(json.dumps([lote, i, valor]).encode()) + b"\n")

            escribir(0, [esquema.huella(datos), ahora])
            i = 0
            for tabla in tablas(datos):
                for fila in filas(con, datos, tabla):
                    i += 1
                    escribir(i, [tabla, fila])
            escribir(i + 1, "fin")
            salida.flush()
            os.fsync(salida.fileno())
        os.link(temporal, archivo)  # Publicación atómica sin sobrescribir otra copia.
        return i
    finally:
        temporal.unlink(missing_ok=True)
        con.rollback()


def restaurar(con, archivo, clave):
    if not re.fullmatch(r"recuperacion_agenda_[a-z0-9_]+", con.database):
        raise ValueError("Se exige una base de recuperación independiente")
    cifrado = Fernet(clave)
    con.start_transaction(isolation_level="SERIALIZABLE")
    try:
        datos = inventario(con)
        sumas = {t: hashlib.sha256() for t in tablas(datos)}
        with con.cursor() as cur, archivo.open("rb") as entrada:
            for tabla in tablas(datos):
                cur.execute(f"SELECT 1 FROM {tabla} LIMIT 1 FOR UPDATE")
                if cur.fetchone():
                    raise ValueError("El destino debe estar vacío")
            lote, n, (huella, creado) = json.loads(cifrado.decrypt(entrada.readline()))
            if n != 0 or huella != esquema.huella(datos):
                raise ValueError("El esquema de destino no coincide")
            for i, linea in enumerate(entrada, 1):
                identificador, numero, registro = json.loads(cifrado.decrypt(linea))
                if identificador != lote or numero != i:
                    raise ValueError("Orden o copia incorrectos")
                if registro == "fin":
                    if entrada.read(1):
                        raise ValueError("Contenido posterior al cierre")
                    break
                tabla, fila = registro
                sumas[tabla].update(json.dumps(fila).encode())
                columnas = campos(datos, tabla)
                valores = [None if v is None else b64decode(v) for v in fila]
                if tabla == "factor_admin":
                    pos = columnas.index("respaldos")
                    valores[pos] = valores[pos].decode()
                cur.execute(f"INSERT INTO {tabla} ({','.join(columnas)}) VALUES ({','.join(['%s']*len(columnas))})",
                            valores)
            else:
                raise ValueError("Copia incompleta")
        for tabla in tablas(datos):
            real = hashlib.sha256()
            for fila in filas(con, datos, tabla):
                real.update(json.dumps(fila).encode())
            if real.digest() != sumas[tabla].digest():
                raise ValueError("Falló la verificación de contenido")
        con.commit()
        return {"filas": i - 1, "antiguedad_s": int(time.time()) - creado}
    except Exception:
        con.rollback()
        raise


def revisar(directorio, clave):
    """Solo lectura. Comprueba el cierre de cada copia y sus registros autenticados."""
    cifrado = Fernet(clave)
    edades = []
    fallos = 0
    ahora = int(time.time())
    for archivo in directorio.glob("*.aybackup"):
        try:
            with archivo.open("rb") as entrada:
                lote, n, (_, creado) = json.loads(cifrado.decrypt(entrada.readline()))
                if n != 0 or creado > ahora:
                    raise ValueError()
                for i, linea in enumerate(entrada, 1):
                    ident, numero, registro = json.loads(cifrado.decrypt(linea))
                    if ident != lote or numero != i:
                        raise ValueError()
                    if registro == "fin":
                        if entrada.read(1):
                            raise ValueError()
                        break
                else:
                    raise ValueError()
                edades.append(ahora - creado)
        except (OSError, ValueError, TypeError, InvalidToken):
            fallos += 1
    return {"respaldo": "fallo" if fallos or not edades or min(edades) >= 18 * 3600 else "ok",
            "revisar_30_dias": sum(edad >= 30 * 86400 for edad in edades), "invalidas": fallos}


def conectar(prefijo, base):
    def valor(nombre):
        return os.environ[prefijo + "_" + nombre]
    if valor("NAME") != base:
        raise ValueError("Destino distinto al indicado")
    return mysql.connector.connect(host=valor("HOST"), port=int(valor("PORT")), user=valor("USER"),
                                   password=valor("PASSWORD"), database=base, time_zone="+00:00",
                                   ssl_ca=valor("SSL_CA"), ssl_verify_identity=True, ssl_verify_cert=True,
                                   connection_timeout=10, allow_local_infile=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("accion", choices=["copiar", "restaurar", "revisar"])
    p.add_argument("base")
    p.add_argument("archivo", type=Path)
    p.add_argument("--esperada", type=int, choices=(28, 29, esquema.VERSION), default=esquema.VERSION)
    a = p.parse_args()
    inicio = time.monotonic()
    try:
        clave = Path(os.environ["RESPALDO_CLAVE_ARCHIVO"]).read_bytes().strip()
        if a.accion == "revisar":
            if a.base != "local":
                raise ValueError()
            informe = revisar(a.archivo, clave)
            print(json.dumps(informe))
            raise SystemExit(int(informe["respaldo"] != "ok"))
        with conectar("ORIGEN" if a.accion == "copiar" else "DESTINO", a.base) as con:
            esquema.verificar(con, a.esperada)
            con.rollback()
            resultado = ({"filas": copiar(con, a.archivo, clave)} if a.accion == "copiar"
                         else restaurar(con, a.archivo, clave))
        print(json.dumps(dict(resultado, utc=datetime.now(timezone.utc).isoformat(),
                              segundos=round(time.monotonic() - inicio, 2))))
    except Exception:
        raise SystemExit("respaldo=fallo Falló la operación. Revisar configuración, permisos, esquema y copia.") from None
