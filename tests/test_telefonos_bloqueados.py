"""Números bloqueados por el dueño: solo valen en su negocio."""
from tests.test_citas_publico import _agendar


def test_dueno_bloquea_y_ese_numero_ya_no_agenda(client, negocio, dueno, fecha_futura):
    r = client.post("/panel/telefonos_bloqueados", json={"telefono": "+52 228 111 2233", "motivo": "Citas falsas"},
                    headers=dueno["headers"])
    assert r.status_code == 200 and r.json()["telefono"] == "2281112233"
    lista = client.get("/panel/telefonos_bloqueados", headers=dueno["headers"]).json()
    assert [(t["telefono"], t["motivo"]) for t in lista] == [("2281112233", "Citas falsas")]
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="2281112233").status_code == 403


def test_bloquear_dos_veces_da_409_y_numero_invalido_422(client, dueno):
    cuerpo = {"telefono": "2281112233"}
    assert client.post("/panel/telefonos_bloqueados", json=cuerpo, headers=dueno["headers"]).status_code == 200
    assert client.post("/panel/telefonos_bloqueados", json=cuerpo, headers=dueno["headers"]).status_code == 409
    assert client.post("/panel/telefonos_bloqueados", json={"telefono": "123"}, headers=dueno["headers"]).status_code == 422


def test_desbloquear_permite_agendar_de_nuevo(client, negocio, dueno, fecha_futura):
    r = client.post("/panel/telefonos_bloqueados", json={"telefono": "2281112233"}, headers=dueno["headers"])
    assert client.delete(f"/panel/telefonos_bloqueados/{r.json()['id']}", headers=dueno["headers"]).status_code == 200
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="2281112233").status_code == 200


def test_el_bloqueo_no_afecta_a_otro_negocio_ni_se_ve_ni_se_borra(client, crear_negocio, dueno, crear_usuario, fecha_futura):
    otro = crear_negocio()
    otro_dueno = crear_usuario(otro["id"], "dueno")
    r = client.post("/panel/telefonos_bloqueados", json={"telefono": "2281112233"}, headers=dueno["headers"])
    assert _agendar(client, otro, fecha_futura, "10:00", telefono="2281112233").status_code == 200
    assert client.get("/panel/telefonos_bloqueados", headers=otro_dueno["headers"]).json() == []
    assert client.delete(f"/panel/telefonos_bloqueados/{r.json()['id']}", headers=otro_dueno["headers"]).status_code == 404


def test_solo_el_dueno_maneja_los_bloqueos(client, negocio, crear_usuario):
    prestador = crear_usuario(negocio["id"], "prestador")
    assert client.get("/panel/telefonos_bloqueados", headers=prestador["headers"]).status_code == 403
