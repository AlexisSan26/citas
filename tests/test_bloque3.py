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
