"""Regresiones de citas en MySQL desechable."""
import pytest


def datos_cita(n, fecha, hora="10:00"):
    return dict(servicio_id=n["corte"], prestador_id=n["luis"], fecha=fecha, hora=hora,
                cliente_nombre="Prueba", cliente_telefono="2281112233")


def reservar(client, n, fecha, sql, **cambios):
    datos = {**datos_cita(n, fecha), **cambios}
    r = client.post(f"/publico/{n['slug']}/agendar", json=datos)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    fila = sql("SELECT id FROM citas WHERE token=%s", (token,), uno=True)
    return f"/cita/{token}", f"/panel/citas/{fila['id']}"


def test_m03_mismo_inicio_conserva_recordatorio_y_no_avisa(client, negocio, fecha_futura, sql, dueno, monkeypatch):
    import push
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    token = publica.split("/")[-1]
    sql("UPDATE citas SET recordatorio_enviado=1 WHERE token=%s", (token,))
    avisos = []
    monkeypatch.setattr(push, "avisar_cita_reprogramada", lambda *args: avisos.append(args))
    datos = {"fecha": fecha_futura, "hora": "10:00"}
    for r in (client.post(publica + "/reprogramar", json=datos),
              client.put(panel + "/reprogramar", headers=dueno["headers"], json=datos)):
        assert r.status_code == 200 and r.json()["sin_cambios"]
    assert sql("SELECT recordatorio_enviado FROM citas WHERE token=%s", (token,), uno=True)["recordatorio_enviado"]
    assert not avisos


@pytest.mark.parametrize("dias", [-1, 0, 1])
def test_m25_origen_y_movimientos(client, negocio, fecha_futura, sql, dueno, dias):
    from datetime import timedelta
    from disponibilidad import ahora_mx
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    origen = ahora_mx().date() + timedelta(days=dias)
    token = publica.split("/")[-1]
    sql("UPDATE citas SET fecha=%s WHERE token=%s", (origen, token))
    mover = {"fecha": fecha_futura, "hora": "12:00"}
    def enviar():
        return client.put(panel + "/reprogramar", headers=dueno["headers"], json=mover)
    r = enviar()
    if dias <= 0:
        assert r.status_code == 409
        mover["confirmar_hoy"] = True
        r = enviar()
    historial = sql("SELECT * FROM movimientos_cita WHERE negocio_id=%s", (negocio["id"],))
    if dias < 0:
        assert r.status_code == 409 and not historial
        assert sql("SELECT fecha FROM citas WHERE token=%s", (token,), uno=True)["fecha"] == origen
    else:
        assert r.status_code == 200 and len(historial) == 1
        assert historial[0]["fecha_anterior"] == origen and str(historial[0]["hora_anterior"]) == "10:00:00"


@pytest.mark.parametrize("global_", [True, False])
def test_m26_bloqueo_y_desbloqueo(client, negocio, fecha_futura, sql, dueno, monkeypatch, global_):
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    def bloqueo(valor):
        if global_:
            monkeypatch.setenv("TELEFONOS_BLOQUEADOS", "+52 2281112233" if valor else "")
        elif valor:
            sql("INSERT INTO telefonos_bloqueados (negocio_id, telefono) VALUES (%s, '2281112233')", (negocio["id"],))
        else:
            sql("DELETE FROM telefonos_bloqueados WHERE negocio_id=%s", (negocio["id"],))
    bloqueo(True)
    horas = publica + "/horas_libres?fecha=" + fecha_futura
    mover = {"fecha": fecha_futura, "hora": "12:00"}
    assert client.get(publica).json()["permite_reprogramar"] is False
    assert client.get(horas).status_code == 403
    assert client.post(publica + "/reprogramar", json=mover).status_code == 403
    assert client.put(panel + "/reprogramar", json=mover, headers=dueno["headers"]).status_code == 200
    bloqueo(False)
    assert client.get(horas).status_code == 200
    mover["hora"] = "14:00"
    assert client.post(publica + "/reprogramar", json=mover).status_code == 200
    bloqueo(True)
    assert client.post(publica + "/cancelar").status_code == 200
