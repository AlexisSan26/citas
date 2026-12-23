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
