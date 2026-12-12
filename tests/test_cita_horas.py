"""
Tests de la Fase 4 (paso 4): GET /cita/{token}/horas_libres, las horas que ve el cliente al cambiar su cita.
"""


def _agendar(client, n, fecha, hora, servicio=None):
    r = client.post(f"/publico/{n['slug']}/agendar", json={
        "prestador_id": n["luis"], "servicio_id": servicio or n["corte"], "fecha": fecha,
        "hora": hora, "cliente_nombre": "Ana López", "cliente_telefono": "2281112233"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_las_horas_de_mi_cita_no_cuentan_la_propia(client, negocio, fecha_futura):
    token = _agendar(client, negocio, fecha_futura, "10:00", servicio=negocio["combo"])   # 10:00 a 11:00
    publicas = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["combo"], "fecha": fecha_futura}).json()["horas"]
    mias = client.get(f"/cita/{token}/horas_libres", params={"fecha": fecha_futura})
    assert mias.status_code == 200, mias.text
    mias = mias.json()["horas"]

    # Para un cliente nuevo, esas horas chocan con la cita; para su dueño, no
    assert not {"09:30", "10:00", "10:30"} & set(publicas)
    assert {"09:30", "10:00", "10:30"} <= set(mias)
    assert mias[0] == "09:00" and "11:00" in mias


def test_cita_cancelada_ya_no_se_puede_mover(client, negocio, fecha_futura):
    token = _agendar(client, negocio, fecha_futura, "12:00")
    assert client.post(f"/cita/{token}/cancelar").status_code == 200
    r = client.get(f"/cita/{token}/horas_libres", params={"fecha": fecha_futura})
    assert r.status_code == 409


def test_token_invalido_o_inexistente(client, fecha_futura):
    assert client.get("/cita/no-es-un-token/horas_libres", params={"fecha": fecha_futura}).status_code == 422
    assert client.get(f"/cita/{'0' * 32}/horas_libres", params={"fecha": fecha_futura}).status_code == 404