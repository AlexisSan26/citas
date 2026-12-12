import os
import mysql.connector
import mysql.connector.pooling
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

# Si se indica el certificado de Aiven, se comprueba que el servidor sea el verdadero
if os.getenv('DB_SSL_CA'):
    _ca = os.getenv('DB_SSL_CA')
    if not os.path.isfile(_ca):
        raise RuntimeError(f"DB_SSL_CA apunta a un archivo que no existe: {_ca}")
    with open(_ca, 'r') as _f:
        if '-----BEGIN CERTIFICATE-----' not in _f.read():
            raise RuntimeError(f"El archivo {_ca} existe pero no contiene un certificado válido")
    db_config.update(ssl_ca=_ca, ssl_verify_cert=True, ssl_verify_identity=True)

# ─── Pool de conexiones ───────────────────────────────────────────────────────
db_pool = mysql.connector.pooling.MySQLConnectionPool(
    pool_name="citaspool_saas",
    pool_size=8,
    pool_reset_session=True,
    connection_timeout=10,
    **db_config
)


# ─── Helpers ──────────────────────────────────────────────────────────────────
def conectar_bd():
    return db_pool.get_connection()