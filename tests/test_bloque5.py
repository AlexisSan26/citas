"""Regresiones de abuso y avisos con destinos sintéticos."""
from types import SimpleNamespace

import requests


def reserva(n, fecha, hora="10:00"):
    return dict(prestador_id=n["luis"], servicio_id=n["corte"], fecha=fecha, hora=hora,
                cliente_nombre="Ana", cliente_telefono="2281112233")


def test_a14_turnstile_sin_claves_rechazo_y_recuperacion(client, negocio, fecha_futura, monkeypatch):
    ruta = "/publico/" + negocio["slug"]
    datos = reserva(negocio, fecha_futura)
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "publica")
    assert not client.get(ruta).json()["turnstile_site_key"]
    assert client.post(ruta + "/agendar", json=datos).status_code == 200
    datos.update(hora="11:00", intento_id="a"*64)
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "privada")
    r = client.get(ruta)
    assert r.json()["turnstile_site_key"] == "publica" and "privada" not in r.text
    def enviar():
        return client.post(ruta + "/agendar", json=datos)
    assert enviar().status_code == 403
    def validar(url, data, timeout, allow_redirects):
        assert url == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
        assert timeout and not allow_redirects and data == {"secret": "privada", "response": datos["turnstile"]}
        if data["response"] == "caida":
            raise requests.Timeout
        return SimpleNamespace(status_code=200, json=lambda: respuesta)
    monkeypatch.setattr(requests, "post", validar)
    datos["turnstile"] = "caida"
    assert enviar().status_code == 503
    datos["turnstile"] = "abc"
    correcta = dict(success=True, hostname="citas.sancodex.com", action="reservar")
    for respuesta in (dict(correcta, success=False), dict(correcta, action="otro"), dict(correcta, hostname="otra.example")):
        assert enviar().status_code == 403
    respuesta = correcta
    cita = enviar().json()
    datos["turnstile"] = "nueva"
    assert enviar().json()["token"] == cita["token"]


def test_a14_volumen_por_negocio_sin_cancelar(client, negocio, dueno, fecha_futura, crear_usuario, crear_negocio, monkeypatch, sql):
    def pico(u):
        return client.get("/panel/agenda", params={"fecha": fecha_futura}, headers=u["headers"]).headers.get("X-Volumen-Reservas")
    for i in range(5):
        datos = reserva(negocio, fecha_futura, f"{10+i}:00")
        datos.update(cliente_telefono=f"228111222{i}", intento_id=str(i)*64)
        for _ in range(2):
            assert client.post("/publico/" + negocio["slug"] + "/agendar", json=datos).status_code == 200
        assert pico(dueno) == ("5" if i == 4 else None)
    assert not pico(crear_usuario(crear_negocio()["id"]))
    assert sql("SELECT COUNT(*) n FROM citas WHERE negocio_id=%s AND estado='activa'", (negocio["id"],), uno=True)["n"] == 5
    monkeypatch.setenv("RESERVAS_UMBRAL", "6")
    assert not pico(dueno)
    from proteccion_reservas import _grupo
    sql("UPDATE limites_acceso SET vence=vence-601 WHERE LEFT(clave,16)=%s ORDER BY vence LIMIT 1", (_grupo(negocio["id"]),))
    monkeypatch.setenv("RESERVAS_UMBRAL", "5")
    assert not pico(dueno)


def test_m08_confirmacion_comercial_y_correccion_privada(client, negocio, dueno, crear_usuario, crear_negocio, fecha_futura, sql, monkeypatch):
    from test_registro import _registrar
    from test_admin import _alta
    admin = crear_usuario(None, "admin")
    assert _registrar(client, monkeypatch, "sintetica@gmail.com", repetir_whatsapp="2282222222").status_code == 400
    assert client.post("/admin/negocios", headers=admin["headers"], json=_alta(repetir_whatsapp="2280000000")).status_code == 422
    datos = dict(reserva(negocio, fecha_futura), intento_id="f"*64)
    url = "/publico/" + negocio["slug"]
    token = client.post(url + "/agendar", json=datos).json()["token"]
    cita = sql("SELECT id FROM citas WHERE token=%s", (token,), uno=True)["id"]
    sql("UPDATE citas SET recordatorio_enviado=1 WHERE id=%s", (cita,))
    def corregir(u):
        return client.post(f"/panel/citas/{cita}/renovar-enlace", headers=u["headers"],
                           json={"telefono": "2281110000", "token_actual": token})
    assert corregir(crear_usuario(crear_negocio()["id"])).status_code == 404
    nuevo = corregir(dueno).json()["token"]
    assert nuevo != token and corregir(dueno).status_code == 409
    assert client.get("/cita/" + token).status_code == 404
    assert client.post(url + "/consultar-intento", json={"intento_id": datos["intento_id"]}).status_code == 410
    fila = client.get("/panel/recordatorios", params={"fecha": fecha_futura}, headers=dueno["headers"]).json()[0]
    assert not fila["recordatorio_enviado"] and fila["whatsapp_url"].startswith("https://wa.me/522281110000?")


def test_m12_anuncio_para_barberias():
    from pathlib import Path
    anuncio = (Path(__file__).resolve().parents[1] / "web/index.html").read_text(encoding="utf-8").lower()
    assert "consultorio" not in anuncio and "salones" not in anuncio
    assert anuncio.count("para barberías") >= 3
