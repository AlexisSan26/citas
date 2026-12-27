"""Ventanas fijas de SlowAPI compartidas por las instancias de la misma base."""
import hmac
import os
import secrets
import time

from limits.storage import Storage
from mysql.connector import Error

from database import conectar_bd


def huella(valor):
    return hmac.digest(os.environ["SECRET_KEY"].encode(), valor.encode(), "sha256")


class VentanasMySQL(Storage):
    STORAGE_SCHEME = ["agendamysql"]
    base_exceptions = Error

    def incr(self, key, expiry, amount=1):
        clave = huella(key)
        with conectar_bd() as db, db.cursor() as cur:
            cur.execute("""
                INSERT INTO limites_acceso (clave, cantidad, vence)
                VALUES (%s, %s, UNIX_TIMESTAMP()+%s) AS nueva
                ON DUPLICATE KEY UPDATE
                  cantidad=IF(limites_acceso.vence<=UNIX_TIMESTAMP(),nueva.cantidad,limites_acceso.cantidad+nueva.cantidad),
                  vence=IF(limites_acceso.vence<=UNIX_TIMESTAMP(),nueva.vence,limites_acceso.vence)
            """, (clave, amount, expiry))
            cur.execute("SELECT cantidad FROM limites_acceso WHERE clave=%s", (clave,))
            cantidad = cur.fetchone()[0]
            db.commit()
            if secrets.randbelow(100) == 0:
                cur.execute("DELETE FROM limites_acceso WHERE vence<=UNIX_TIMESTAMP() ORDER BY vence LIMIT 200")
                db.commit()
            return cantidad

    def _fila(self, key):
        with conectar_bd() as db, db.cursor() as cur:
            cur.execute("SELECT cantidad, vence FROM limites_acceso WHERE clave=%s AND vence>UNIX_TIMESTAMP()",
                        (huella(key),))
            return cur.fetchone() or (0, time.time())

    def get(self, key):
        return self._fila(key)[0]

    def get_expiry(self, key):
        return self._fila(key)[1]

    def check(self):
        try:
            self.get("salud")
            return True
        except Error:
            return False

    def clear(self, key):
        with conectar_bd() as db, db.cursor() as cur:
            cur.execute("DELETE FROM limites_acceso WHERE clave=%s", (huella(key),))
            db.commit()

    def reset(self):
        if not os.getenv("DB_NAME", "").startswith("citas_test") or os.getenv("ENV") != "development":
            raise NotImplementedError
        with conectar_bd() as db, db.cursor() as cur:
            cur.execute("DELETE FROM limites_acceso")
            db.commit()
            return cur.rowcount


def espera_login(clave):
    with conectar_bd() as db, db.cursor() as cur:
        cur.execute("SELECT esperar_hasta - UNIX_TIMESTAMP() FROM limites_acceso WHERE clave=%s AND esperar_hasta>UNIX_TIMESTAMP()", (clave,))
        return max(0, (cur.fetchone() or (0,))[0])


def fallo_login(clave):
    # No prolongar el castigo con peticiones simultáneas o durante la espera.
    with conectar_bd() as db, db.cursor() as cur:
        cur.execute("""INSERT INTO limites_acceso (clave, cantidad, vence)
                       VALUES (%s, 0, UNIX_TIMESTAMP()+900)
                       ON DUPLICATE KEY UPDATE cantidad=IF(vence<=UNIX_TIMESTAMP(),0,cantidad)""", (clave,))
        cur.execute("""SELECT cantidad, esperar_hasta > UNIX_TIMESTAMP()
                       FROM limites_acceso WHERE clave=%s FOR UPDATE""", (clave,))
        cantidad, esperando = cur.fetchone()
        if esperando:
            return 0
        cantidad += 1
        pausa = 0 if cantidad < 3 else min(60, 2 ** min(cantidad - 2, 6))
        cur.execute("""UPDATE limites_acceso SET cantidad=%s, esperar_hasta=UNIX_TIMESTAMP()+%s,
                       vence=UNIX_TIMESTAMP()+900 WHERE clave=%s""", (cantidad, pausa, clave))
        db.commit()
        return cantidad


def limpiar_login(clave):
    with conectar_bd() as db, db.cursor() as cur:
        cur.execute("DELETE FROM limites_acceso WHERE clave=%s", (clave,))
        db.commit()
