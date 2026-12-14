"""Tests del superadmin (Fase 5): permisos, alta, activar, vencimiento y contraseña."""
import itertools
import pytest

_n = itertools.count(1)


@pytest.fixture
def admin(client, crear_usuario):
    return crear_usuario(None, "admin")["headers"]


def _alta(**cambios):
    i = next(_n)
    datos = {"nombre": f"Uñas Lola {i}", "slug": f"lola-{i}", "tipo": "unas", "whatsapp": "2281234567",
             "email": f"Lola{i}@Test.local", "password": "secreta123", "vence_el": None}
    return {**datos, **cambios}


def _crear(client, admin, **cambios):
    datos = _alta(**cambios)
    r = client.post("/admin/negocios", json=datos, headers=admin)
    assert r.status_code == 200, r.text
    return {**datos, "id": r.json()["id"]}


def _login(client, n, password="secreta123"):
    return client.post("/login", json={"email": n["email"], "password": password})


def _sesion(client, n):
    return {"Authorization": f"Bearer {_login(client, n).json()['access_token']}"}


def test_un_dueno_no_entra_al_superadmin(client, dueno):
    h = dueno["headers"]
    assert client.get("/admin/negocios").status_code == 401
    assert client.get("/admin/negocios", headers=h).status_code == 403
    assert client.post("/admin/negocios", json=_alta(), headers=h).status_code == 403
    for ruta, cuerpo in (("activo", {"activo": False}), ("vence", {"vence_el": None}),
                         ("password", {"password": "otra123"})):
        assert client.put(f"/admin/negocios/1/{ruta}", json=cuerpo, headers=h).status_code == 403


def test_alta_crea_negocio_y_dueno(client, admin):
    n = _crear(client, admin)
    assert client.get("/yo", headers=_sesion(client, n)).json()["slug"] == n["slug"]
    assert client.get(f"/publico/{n['slug']}").status_code == 200
    fila = next(x for x in client.get("/admin/negocios", headers=admin).json() if x["id"] == n["id"])
    assert fila["email"] == n["email"].lower() and fila["whatsapp"] == "522281234567"
    assert fila["activo"] is True and fila["vencido"] is False


def test_alta_repetida_no_deja_nada_a_medias(client, admin, sql):
    n = _crear(client, admin)
    assert client.post("/admin/negocios", json=_alta(slug=n["slug"]), headers=admin).status_code == 409
    nuevo = _alta(email=n["email"].upper())
    assert client.post("/admin/negocios", json=nuevo, headers=admin).status_code == 409
    assert sql("SELECT id FROM negocios WHERE slug = %s", (nuevo["slug"],), uno=True) is None


@pytest.mark.parametrize("cambios", [{"slug": "negocio"}, {"slug": "admin"}, {"slug": "el filo"},
                                     {"slug": "uñas"}, {"email": "sin-arroba"}, {"password": "123"}])
def test_alta_con_datos_invalidos(client, admin, cambios):
    assert client.post("/admin/negocios", json=_alta(**cambios), headers=admin).status_code == 422


def test_desactivar_cierra_panel_y_pagina_publica(client, admin):
    n = _crear(client, admin)
    h = _sesion(client, n)
    assert client.get("/panel/agenda", headers=h).status_code == 200   # queda en caché
    url = f"/admin/negocios/{n['id']}/activo"
    assert client.put(url, json={"activo": False}, headers=admin).status_code == 200
    assert client.get("/panel/agenda", headers=h).status_code == 401
    assert client.get(f"/publico/{n['slug']}").status_code == 404
    assert client.put(url, json={"activo": True}, headers=admin).status_code == 200
    assert client.get("/panel/agenda", headers=h).status_code == 200


def test_vencimiento(client, admin):
    n = _crear(client, admin)
    h = _sesion(client, n)
    assert client.get("/panel/agenda", headers=h).status_code == 200
    url = f"/admin/negocios/{n['id']}/vence"
    assert client.put(url, json={"vence_el": "2020-01-01"}, headers=admin).status_code == 200
    assert client.get("/panel/agenda", headers=h).status_code == 402
    assert client.get(f"/publico/{n['slug']}").status_code == 404
    assert client.put(url, json={"vence_el": None}, headers=admin).status_code == 200
    assert client.get("/panel/agenda", headers=h).status_code == 200


def test_restablecer_password_cierra_sesiones(client, admin):
    n = _crear(client, admin)
    h = _sesion(client, n)
    assert client.get("/panel/agenda", headers=h).status_code == 200
    r = client.put(f"/admin/negocios/{n['id']}/password", json={"password": "nueva456"}, headers=admin)
    assert r.status_code == 200, r.text
    assert client.get("/panel/agenda", headers=h).status_code == 401
    assert _login(client, n).status_code == 401
    assert _login(client, n, "nueva456").status_code == 200


def test_negocio_inexistente(client, admin):
    assert client.put("/admin/negocios/999999/activo", json={"activo": True}, headers=admin).status_code == 404