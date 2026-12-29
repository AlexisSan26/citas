from unittest.mock import Mock

import pytest
import requests

from esquema import VERSION
from scripts.monitor import comprobar


def test_a09_sonda_usa_mysql_y_verifica_despliegue_aparte(client, monkeypatch):
    import main
    url = "https://pruebas.invalid/salud"
    sha = "a" * 40
    monkeypatch.setenv("RENDER_GIT_COMMIT", sha)
    monkeypatch.setattr(main.app.state, "version_detectada", f"{VERSION:03}", raising=False)
    def leer(*args, **kwargs):
        assert not kwargs["allow_redirects"]
        return client.get("/salud")
    assert comprobar(url, sha, leer) == "ok"
    assert comprobar(url, "b" * 40, leer) == "revision"
    main.app.state.version_detectada = None
    assert comprobar(url, sha, leer) == "esquema"
    assert comprobar(url, obtener=leer) == "ok"
    monkeypatch.setattr(main, "conectar_bd", Mock(side_effect=RuntimeError()))
    assert comprobar(url, obtener=leer) == "mysql"
    assert comprobar(url, obtener=Mock(side_effect=requests.Timeout)) == "salud"
    with pytest.raises(ValueError):
        comprobar("https://pruebas.invalid/", obtener=leer)


def test_m22_aviso_aislado_solo_codigos(monkeypatch):
    from scripts.alertas import procesar
    enviar = Mock(return_value=Mock(status_code=200))
    monkeypatch.setattr(requests, "post", enviar)
    lineas = ["monitor=salud", "agotado=1", "operacion=volumen_reservas",
              "Recuperación no enviada", "ruta=/publico/{slug}/agendar estado=503 privado",
              "ruta=/cita/privado estado=500"]
    esperados = ["api_5xx", "correo", "pool", "reserva_fallida", "salud", "volumen_reservas"]
    assert procesar(lineas) == esperados
    enviar.assert_not_called()
    monkeypatch.setenv("ALERTAS_EMAIL", "alertas@example.org")
    procesar(lineas, enviar=True)
    assert enviar.call_args.kwargs["json"]["text"].splitlines() == esperados
    assert "privado" not in str(enviar.call_args)
    enviar.return_value.status_code = 307
    with pytest.raises(RuntimeError):
        procesar(lineas, enviar=True)
    assert enviar.call_count == 2


def test_a09_dos_fallos_seguidos_y_recuperacion_inmediata(tmp_path):
    from scripts.monitor import observar
    for fallo in ("salud", "mysql"):
        archivo = tmp_path / fallo
        estados = [fallo, "ok", fallo, fallo, fallo, "ok", "ok"]
        assert [observar(x, archivo) for x in estados] == [
            "pendiente", "ok", "pendiente", fallo, "continua", "recuperado", "ok"]
