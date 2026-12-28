import runpy
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize("valor,esperado", [(None, 8), ("1", 1), ("32", 32)])
def test_pool_usa_el_tamano_configurado(monkeypatch, valor, esperado):
    pool = Mock()
    monkeypatch.setattr("mysql.connector.pooling.MySQLConnectionPool", pool)
    if valor is None:
        monkeypatch.delenv("DB_POOL_SIZE", raising=False)
    else:
        monkeypatch.setenv("DB_POOL_SIZE", valor)
    runpy.run_module("database")
    assert pool.call_args.kwargs["pool_size"] == esperado
    assert pool.call_args.kwargs["pool_reset_session"] is False  # Prestamo limpia antes de devolver al pool.


@pytest.mark.parametrize("valor", ["0", "33", "abc", "1.5", ""])
def test_tamano_invalido_se_rechaza_antes_de_conectar(monkeypatch, valor):
    pool = Mock()
    monkeypatch.setattr("mysql.connector.pooling.MySQLConnectionPool", pool)
    monkeypatch.setenv("DB_POOL_SIZE", valor)
    with pytest.raises(RuntimeError, match="DB_POOL_SIZE"):
        runpy.run_module("database")
    pool.assert_not_called()
