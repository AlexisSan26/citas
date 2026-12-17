"""Agendar y reprogramar desde el panel."""


def _cita(n, fecha, hora="10:00", **extra):
    return {"prestador_id": n["luis"], "servicio_id": n["combo"], "fecha": fecha, "hora": hora,
            "cliente_nombre": "Juan Pérez", **extra}


def test_agendar_sin_telefono_y_sin_traslapes(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    assert client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h).status_code == 200
    r = client.post("/panel/citas", json=_cita(negocio, fecha_futura, "10:30"), headers=h)
    assert r.status_code == 409
    assert client.get(f"/panel/recordatorios?fecha={fecha_futura}", headers=h).json() == []


def test_reprogramar(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    id_cita = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h).json()["id"]
    r = client.put(f"/panel/citas/{id_cita}/reprogramar",
                   json={"fecha": fecha_futura, "hora": "10:30"}, headers=h)   # se traslapa consigo misma: permitido
    assert r.status_code == 200
    agenda = client.get(f"/panel/agenda?fecha={fecha_futura}", headers=h).json()
    assert agenda[0]["hora_inicio"] == "10:30"


def test_no_toca_otro_negocio(client, negocio, dueno, crear_negocio, crear_usuario, fecha_futura):
    otro = crear_usuario(crear_negocio()["id"])["headers"]
    r = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=otro)
    assert r.status_code == 404
    id_cita = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=dueno["headers"]).json()["id"]
    r = client.put(f"/panel/citas/{id_cita}/reprogramar",
                   json={"fecha": fecha_futura, "hora": "12:00"}, headers=otro)
    assert r.status_code == 404



def test_avisa_citas_afectadas(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    base = f"/panel/prestadores/{negocio['luis']}"
    client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h)   # 10:00 a 11:00

    def horario(inicio, fin):
        rangos = [{"dia_semana": d, "hora_inicio": inicio, "hora_fin": fin} for d in range(7)]
        return client.put(f"{base}/horarios", json=rangos, headers=h).json()["citas_en_conflicto"]

    assert horario("10:00", "11:00") == []
    assert len(horario("10:30", "20:00")) == 1

    def activo(valor):
        datos = {"nombre": "Luis", "activo": valor, "servicio_ids": [negocio["combo"]]}
        return client.put(base, json=datos, headers=h).json()["citas_en_conflicto"]

    assert activo(True) == []
    assert [c["cliente_nombre"] for c in activo(False)] == ["Juan Pérez"]