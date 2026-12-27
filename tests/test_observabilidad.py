import logging
from uuid import UUID


def test_registro_usa_ruta_declarada_y_no_registra_datos_de_peticion(client, caplog):
    with caplog.at_level(logging.INFO, logger="api"):
        r = client.get("/cita/dato-privado-en-ruta?extra=dato-privado-en-consulta", headers={
            "Authorization": "Bearer dato-privado-en-cabecera", "X-Request-ID": "identificador-externo"
        })
        otro = client.get("/desconocida/dato-privado", headers={"Origin": "http://localhost:5500"})
    assert r.status_code == 422
    assert otro.status_code == 404
    id_peticion = r.headers["x-request-id"]
    assert UUID(hex=id_peticion).version == 4
    assert id_peticion != otro.headers["x-request-id"]
    assert "x-request-id" in otro.headers["access-control-expose-headers"].lower()
    mensajes = [registro.getMessage() for registro in caplog.records if registro.name == "api"]
    assert len(mensajes) == 2
    assert f"request_id={id_peticion} ruta=/cita/{{token}} estado=422 duracion_ms=" in mensajes[0]
    assert "ruta=sin_ruta estado=404" in mensajes[1]
    assert all("dato-privado" not in msg and "identificador-externo" not in msg for msg in mensajes)


def test_429_se_puede_contar_por_operacion(client, monkeypatch, caplog):
    from auth import limiter, limite_sondas

    monkeypatch.setattr(limiter, "enabled", True)
    limite_sondas.reset()
    try:
        with caplog.at_level(logging.INFO, logger="api"):
            for _ in range(300):
                assert client.get("/").status_code == 200
            assert client.get("/?extra=privado").status_code == 429
        rechazos = [r.getMessage() for r in caplog.records if r.name == "api" and "estado=429" in r.getMessage()]
        assert len(rechazos) == 1
        assert "ruta=/ estado=429" in rechazos[0] and "metodo=GET" in rechazos[0]
        assert "privado" not in rechazos[0]
    finally:
        limite_sondas.reset()


def test_m14_sondas_no_dependen_de_contadores_mysql(client, monkeypatch):
    import auth
    import limites
    import main
    monkeypatch.setattr(auth.limiter, "enabled", True)
    def caida():
        raise RuntimeError("Corte simulado")
    monkeypatch.setattr(limites, "conectar_bd", caida)
    monkeypatch.setattr(main, "conectar_bd", caida)
    assert client.get("/").status_code == 200
    assert client.get("/salud").status_code == 503


def test_ip_asgi_solo_acepta_reenvio_desde_proxy_de_confianza(_test_schema_listo):
    from auth import _ip_cliente
    from starlette.requests import Request
    from starlette.responses import PlainTextResponse
    from starlette.testclient import TestClient
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    async def origen(scope, receive, send):
        await PlainTextResponse(_ip_cliente(Request(scope)))(scope, receive, send)

    app = ProxyHeadersMiddleware(origen, trusted_hosts=["192.0.2.1"])
    headers = {"X-Forwarded-For": "192.0.2.99, 192.0.2.5", "CF-Connecting-IP": "192.0.2.99"}
    for origen_ip, esperado in [("192.0.2.1", "192.0.2.5"), ("192.0.2.2", "192.0.2.2")]:
        assert TestClient(app, client=(origen_ip, 9000)).get("/", headers=headers).text == esperado
