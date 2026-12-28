"""El pool espera a que se libere una conexión en lugar de fallar al instante."""
import threading
import time
import pytest
from mysql.connector.errors import PoolError


def test_conectar_bd_espera_una_conexion_libre(client, caplog):
    import database

    ocupadas = [database.conectar_bd() for _ in range(database.db_pool.pool_size)]
    threading.Timer(0.3, ocupadas[0].close).start()
    inicio = time.monotonic()
    with caplog.at_level("INFO", logger="database"):
        extra = database.conectar_bd()          # antes fallaba al instante con PoolError
    assert time.monotonic() - inicio >= 0.2
    extra.close()
    for c in ocupadas[1:]:
        c.close()
    assert any(r.getMessage().startswith("espera_pool_ms=") and r.args[0] >= 200 for r in caplog.records)


def test_conectar_bd_se_rinde_si_nunca_se_libera(client, monkeypatch):
    import database

    monkeypatch.setattr(database, "ESPERA_POOL_SEG", 0.2)
    ocupadas = [database.conectar_bd() for _ in range(database.db_pool.pool_size)]
    try:
        with pytest.raises(PoolError):
            database.conectar_bd()
    finally:
        for c in ocupadas:
            c.close()


def test_pool_agotado_responde_503_con_retry_after(client, dueno, monkeypatch):
    import auth

    def pool_agotado():
        raise PoolError("pool de conexiones agotado")

    monkeypatch.setattr(auth, "conectar_bd", pool_agotado)
    respuesta = client.get("/yo", headers=dueno["headers"])

    assert respuesta.status_code == 503
    assert respuesta.json()["detail"] == "Servicio temporalmente saturado. Intenta de nuevo en unos segundos."
    assert respuesta.headers["retry-after"] == "2"



def test_api_entrega_cabeceras_de_seguridad_en_respuestas_normales_y_errores(client):
    for respuesta in (client.get("/"), client.get("/ruta-que-no-existe")):
        assert respuesta.headers["x-content-type-options"] == "nosniff"
        assert respuesta.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert respuesta.headers["x-frame-options"] == "DENY"
        assert respuesta.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"


def test_respuestas_con_token_de_cita_no_se_almacenan_ni_indexan(client):
    respuesta = client.get("/cita/" + ("a" * 32))
    assert respuesta.status_code == 404
    assert respuesta.headers["cache-control"] == "no-store, private"
    assert respuesta.headers["pragma"] == "no-cache"
    assert respuesta.headers["referrer-policy"] == "no-referrer"
    assert respuesta.headers["x-robots-tag"] == "noindex, nofollow, noarchive"



def test_cors_solo_permite_origenes_configurados(client):
    permitido = client.options(
        "/login",
        headers={
            "Origin": "http://localhost:63342",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert permitido.status_code == 200
    assert permitido.headers["access-control-allow-origin"] == "http://localhost:63342"

    rechazado = client.options(
        "/login",
        headers={
            "Origin": "https://sitio-malicioso.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert rechazado.status_code == 400
    assert "access-control-allow-origin" not in rechazado.headers


def test_pagina_publica_de_citas_no_filtra_tokens_como_referer():
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "web" / "cita.html").read_text(encoding="utf-8")
    assert '<meta name="referrer" content="no-referrer">' in html


def test_logs_de_pool_no_exponen_tokens_de_cita(client, monkeypatch, caplog):
    import logging
    import routers.publico

    token = "b" * 32

    def pool_agotado():
        raise PoolError("pool de conexiones agotado")

    monkeypatch.setattr(routers.publico, "conectar_bd", pool_agotado)
    with caplog.at_level(logging.WARNING, logger="database"):
        respuesta = client.get(f"/cita/{token}")

    assert respuesta.status_code == 503
    assert token not in caplog.text
    assert "/cita/[TOKEN]" in caplog.text


def test_filtro_access_log_redacta_token_de_cita_y_query(_test_schema_listo):
    import logging
    from main import _RedactarTokenAccessLog

    token = "c" * 32
    filtro = _RedactarTokenAccessLog()
    registro_api = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1", "GET", f"/cita/{token}/cancelar", "1.1", 200), None
    )
    registro_web = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1", "GET", f"/cita.html?t={token}", "1.1", 200), None
    )

    assert filtro.filter(registro_api)
    assert filtro.filter(registro_web)
    assert token not in registro_api.getMessage()
    assert token not in registro_web.getMessage()
    assert "/cita/[TOKEN]/cancelar" in registro_api.getMessage()
    assert "/cita.html?t=[TOKEN]" in registro_web.getMessage()

    registro_cotizacion = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1", "GET", f"/panel/horas_libres?cotizacion={token}&prestador_id=1", "1.1", 200), None
    )
    assert filtro.filter(registro_cotizacion)
    assert token not in registro_cotizacion.getMessage()
    assert "?cotizacion=[TOKEN]&prestador_id=1" in registro_cotizacion.getMessage()



def test_salud_confirma_conectividad_mysql(client):
    respuesta = client.get("/salud")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}


def test_salud_devuelve_503_si_mysql_no_responde(client, monkeypatch):
    import main

    def mysql_no_disponible():
        raise RuntimeError("fallo interno de conexión")

    monkeypatch.setattr(main, "conectar_bd", mysql_no_disponible)
    respuesta = client.get("/salud")

    assert respuesta.status_code == 503
    assert respuesta.json()["detail"] == "Servicio temporalmente no disponible"


def test_salud_devuelve_conexion_al_pool_si_falla_cierre_cursor(client, monkeypatch, caplog):
    import logging
    import main

    class CursorFalla:
        def execute(self, query):
            assert query == "SELECT 1"

        def fetchone(self):
            return (1,)

        def close(self):
            raise RuntimeError("fallo simulado al cerrar cursor")

    class ConexionFalsa:
        devuelta = False

        def cursor(self):
            return CursorFalla()

        def close(self):
            self.devuelta = True

    conexion = ConexionFalsa()
    monkeypatch.setattr(main, "conectar_bd", lambda: conexion)

    with caplog.at_level(logging.ERROR, logger="salud"):
        respuesta = client.get("/salud")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}
    assert conexion.devuelta is True
    assert "No se pudo cerrar el cursor" in caplog.text


def test_cerrar_recursos_devuelve_conexion_si_falla_cierre_cursor(_test_schema_listo, caplog):
    import logging

    import database

    class CursorFalla:
        def close(self):
            raise RuntimeError("fallo simulado al cerrar cursor")

    class Conexion:
        devuelta = False

        def close(self):
            self.devuelta = True

    conexion = Conexion()
    with caplog.at_level(logging.ERROR, logger="database"):
        database.cerrar_recursos(CursorFalla(), conexion)

    assert conexion.devuelta is True
    assert "No se pudo cerrar un cursor MySQL" in caplog.text


def test_cerrar_recursos_no_interrumpe_si_falla_devolucion_conexion(_test_schema_listo, caplog):
    import logging

    import database

    class ConexionFalla:
        def close(self):
            raise RuntimeError("fallo simulado al devolver conexión")

    with caplog.at_level(logging.ERROR, logger="database"):
        database.cerrar_recursos(None, ConexionFalla())

    assert "No se pudo devolver una conexión MySQL al pool" in caplog.text


def test_revertir_transaccion_no_oculta_error_original(_test_schema_listo, caplog):
    import logging

    import database

    class ConexionFalla:
        def rollback(self):
            raise RuntimeError("fallo simulado de rollback")

    with caplog.at_level(logging.ERROR, logger="database"):
        resultado = database.revertir_transaccion(ConexionFalla(), "prueba")

    assert resultado is False
    assert "No se pudo revertir la transacción durante prueba" in caplog.text


def test_revertir_transaccion_devuelve_true_si_funciona(_test_schema_listo):
    import database

    class Conexion:
        revertida = False

        def rollback(self):
            self.revertida = True

    conexion = Conexion()
    assert database.revertir_transaccion(conexion, "prueba") is True
    assert conexion.revertida is True



def test_es_error_bloqueo_mysql_identifica_deadlock_y_timeout(_test_schema_listo):
    import database

    class ErrorMySQL:
        def __init__(self, errno):
            self.errno = errno

    assert database.es_error_bloqueo_mysql(ErrorMySQL(1213)) is True
    assert database.es_error_bloqueo_mysql(ErrorMySQL(1205)) is True
    assert database.es_error_bloqueo_mysql(ErrorMySQL(1062)) is False
    assert database.es_error_bloqueo_mysql(RuntimeError("otro error")) is False

def test_login_libera_mysql_antes_de_verificar_password(client, monkeypatch):
    from unittest.mock import Mock
    import auth

    conexion = Mock()
    conexion.cursor.return_value.fetchone.return_value = None
    monkeypatch.setattr(auth, "conectar_bd", lambda: conexion)

    def verificar(password, huella):
        conexion.close.assert_called_once_with()
        assert huella == auth._HASH_FALSO
        return False

    monkeypatch.setattr(auth.pwd_context, "verify", verificar)
    assert client.post("/login", json={"email": "ausente@example.org", "password": "prueba123"}).status_code == 401


def test_m30_reset_fallido_no_hereda_sesion(app, monkeypatch, caplog):
    import database
    from mysql.connector.connection_cext import CMySQLConnection
    from mysql.connector.pooling import MySQLConnectionPool

    pool = MySQLConnectionPool(pool_name="fallo", pool_size=1,
                               pool_reset_session=database.db_pool.reset_session, **database.db_config)
    monkeypatch.setattr(database, "db_pool", pool)

    def fallo(self):
        raise RuntimeError("reset simulado")

    for _ in range(2):
        with monkeypatch.context() as simular:
            conexion = database.conectar_bd()
            with conexion.cursor() as cursor:
                cursor.execute("SELECT @prueba_aislamiento, GET_LOCK('prueba_aislamiento',0)")
                assert cursor.fetchone() == (None, 1)
                cursor.execute("SET @prueba_aislamiento=42")
            simular.setattr(CMySQLConnection, "reset_session", fallo)
            database.cerrar_recursos(None, conexion)
    with database.conectar_bd() as otra, otra.cursor() as cursor:
        cursor.execute("SELECT @prueba_aislamiento, IS_FREE_LOCK('prueba_aislamiento')")
        assert cursor.fetchone() == (None, 1)
    assert "fallos_consecutivos=2" in caplog.text
