from threading import Lock
import os
import time
import logging
import mysql.connector
import mysql.connector.pooling
from mysql.connector.errors import PoolError
from dotenv import load_dotenv

load_dotenv()

db_config = {
    'host': os.getenv('DB_HOST'),
    'port': int(os.getenv('DB_PORT', 28257)),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_NAME'),
    'ssl_disabled': False,
    'time_zone': '-06:00',
}

# En el servidor nunca degradar la conexión a TLS sin verificar la identidad.
if os.getenv("ENV") != "development" and not os.getenv("DB_SSL_CA"):
    raise RuntimeError("DB_SSL_CA es obligatorio fuera de desarrollo.")
if os.getenv('DB_SSL_CA'):
    _ca = os.getenv('DB_SSL_CA')
    if not os.path.isfile(_ca):
        raise RuntimeError(f"DB_SSL_CA apunta a un archivo que no existe: {_ca}")
    with open(_ca, 'r') as _f:
        if '-----BEGIN CERTIFICATE-----' not in _f.read():
            raise RuntimeError(f"El archivo {_ca} existe pero no contiene un certificado válido")
    db_config.update(ssl_ca=_ca, ssl_verify_cert=True, ssl_verify_identity=True)

# ─── Pool de conexiones ───────────────────────────────────────────────────────
def _tamano_pool() -> int:
    maximo = mysql.connector.pooling.CNX_POOL_MAXSIZE
    try:
        tamano = int(os.getenv("DB_POOL_SIZE", "8"))
    except ValueError as exc:
        raise RuntimeError(f"DB_POOL_SIZE debe ser un entero entre 1 y {maximo}.") from exc
    if not 1 <= tamano <= maximo:
        raise RuntimeError(f"DB_POOL_SIZE debe ser un entero entre 1 y {maximo}.")
    return tamano


db_pool = mysql.connector.pooling.MySQLConnectionPool(
    pool_name="citaspool_saas",
    pool_size=_tamano_pool(),
    pool_reset_session=False,
    connection_timeout=10,
    **db_config
)


# ─── Helpers ──────────────────────────────────────────────────────────────────
ESPERA_POOL_SEG = 8   # cuánto espera una petición por una conexión libre antes de rendirse


# El conector devuelve la conexión en finally aunque falle reset_session.
# Hacer el reset explícito mientras el préstamo sigue siendo exclusivo.
_fallos = 0
_candado = Lock()


_ocupadas = 0
_saturado_desde = None
_avisado = False


def _medir_pool(cambio):
    global _ocupadas, _saturado_desde, _avisado
    with _candado:
        ahora = time.monotonic()
        if _saturado_desde is not None and not _avisado and ahora - _saturado_desde >= 60:
            logging.getLogger("database").warning("pool_sostenido=1")
            _avisado = True
        _ocupadas += cambio
        if _ocupadas * 5 <= db_pool.pool_size * 4:
            _saturado_desde, _avisado = None, False
        elif _saturado_desde is None:
            _saturado_desde = ahora


def _resultado_limpieza(correcta):
    global _fallos
    with _candado:
        _fallos = 0 if correcta else _fallos + 1
        if _fallos >= 2:
            logging.getLogger("database").critical("Limpieza MySQL fallos_consecutivos=%d", _fallos)


class Prestamo:
    def __init__(self, conexion):
        self.conexion = conexion

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def __getattr__(self, nombre):
        return getattr(self.conexion, nombre)

    def close(self):
        conexion, self.conexion = self.conexion, None
        if conexion is None:
            return
        correcta = False
        try:
            try:
                conexion.reset_session()
                correcta = True
            except Exception:
                logging.getLogger("database").error("Falló el reset MySQL. Se retira la sesión.")
                try:
                    conexion.disconnect()
                except Exception:
                    # No poner en circulación un canal cuyo cierre no se confirmó.
                    logging.getLogger("database").critical("Falló la desconexión MySQL. Se repone el lugar.")
                    db_pool.add_connection()
                    return
            conexion.close()
        except Exception:
            correcta = False
            logging.getLogger("database").exception("No se pudo devolver una conexión MySQL al pool")
        finally:
            _medir_pool(-1)
            _resultado_limpieza(correcta)


def conectar_bd():
    """Pide una conexión al pool; si todas están ocupadas, espera a que se libere una."""
    inicio = time.monotonic()
    limite = inicio + ESPERA_POOL_SEG
    esperando = False
    while True:
        try:
            conexion = db_pool.get_connection()
        except PoolError:
            _medir_pool(0)
            esperando = True
            if time.monotonic() >= limite:
                logging.getLogger("database").warning("espera_pool_ms=%.1f agotado=1", (time.monotonic() - inicio) * 1000)
                raise
            time.sleep(0.05)
            continue
        if esperando:
            logging.getLogger("database").info("espera_pool_ms=%.1f agotado=0", (time.monotonic() - inicio) * 1000)
        _medir_pool(1)
        return Prestamo(conexion)


def cerrar_recursos(cursor, conexion):
    """Cierra el cursor y devuelve la conexión aunque falle una de las limpiezas."""
    if cursor is not None:
        try:
            cursor.close()
        except Exception:
            logging.getLogger("database").exception("No se pudo cerrar un cursor MySQL")
    if conexion is not None:
        try:
            conexion.close()
        except Exception:
            logging.getLogger("database").exception("No se pudo devolver una conexión MySQL al pool")


def es_error_bloqueo_mysql(error):
    """Identifica deadlock (1213) y lock wait timeout (1205) de MySQL."""
    return getattr(error, "errno", None) in (1205, 1213)


def revertir_transaccion(conexion, contexto="operación MySQL"):
    """Intenta revertir sin ocultar la excepción original si el rollback también falla."""
    if conexion is None:
        return False
    try:
        conexion.rollback()
        return True
    except Exception:
        logging.getLogger("database").exception(
            "No se pudo revertir la transacción durante %s", contexto
        )
        return False
