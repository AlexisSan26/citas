from datetime import timedelta

import pytest

from disponibilidad import ahora_mx


@pytest.fixture
def superadmin(client, crear_usuario):
    return crear_usuario(None, "admin")["headers"]


def test_a03_catalogo_de_ejemplo_requiere_confirmacion(client, monkeypatch, sql, negocio):
    from test_registro import _registrar
    token = _registrar(client, monkeypatch, email="revision@gmail.com", slug="borrador", whatsapp="2281117788").json()["access_token"]
    h = {"Authorization": "Bearer " + token}
    assert client.get(f"/publico/{negocio['slug']}").status_code == 200
    assert not client.get("/yo", headers=h).json()["publicado"]
    assert client.get("/publico/borrador").status_code == 404
    revision = dict(precios=True, equipo=True, horarios=True, contacto=True)
    for clave in revision:
        assert client.put("/panel/publicar", headers=h, json={**revision, clave: False}).status_code == 422
    assert client.get("/publico/borrador").status_code == 404
    assert client.put("/panel/publicar", headers=h, json=revision).status_code == 200
    assert client.get("/publico/borrador").status_code == 200
    assert sql("SELECT publicado_el FROM negocios WHERE slug='borrador'", uno=True)["publicado_el"] == ahora_mx().date()
