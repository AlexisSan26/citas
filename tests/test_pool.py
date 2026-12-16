"""El pool espera a que se libere una conexión en lugar de fallar al instante."""
import threading
import time
import pytest
from mysql.connector.errors import PoolError
import database


def test_conectar_bd_espera_una_conexion_libre(client):
    ocupadas = [database.conectar_bd() for _ in range(database.db_pool.pool_size)]
    threading.Timer(0.3, ocupadas[0].close).start()
    inicio = time.monotonic()
    extra = database.conectar_bd()          # antes fallaba al instante con PoolError
    assert time.monotonic() - inicio >= 0.2
    extra.close()
    for c in ocupadas[1:]:
        c.close()


def test_conectar_bd_se_rinde_si_nunca_se_libera(client, monkeypatch):
    monkeypatch.setattr(database, "ESPERA_POOL_SEG", 0.2)
    ocupadas = [database.conectar_bd() for _ in range(database.db_pool.pool_size)]
    try:
        with pytest.raises(PoolError):
            database.conectar_bd()
    finally:
        for c in ocupadas:
            c.close()