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
    assert comprobar(url, obtener=leer) == "salud"
    assert comprobar(url, obtener=Mock(side_effect=requests.Timeout)) == "salud"
    with pytest.raises(ValueError):
        comprobar("https://pruebas.invalid/", obtener=leer)
