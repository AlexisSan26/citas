"""Acceso con cuentas sintéticas, sin conectar al proveedor de correo."""
import pytest


def correo_falso(monkeypatch):
    from routers import recuperacion
    from types import SimpleNamespace
    enviados = []
    def enviar(url, **opciones):
        assert url == "https://api.resend.com/emails" and not opciones["allow_redirects"]
        enviados.append(opciones["json"])
        return SimpleNamespace(status_code=200)
    monkeypatch.setenv("RESEND_API_KEY", "prueba")
    monkeypatch.setenv("RESEND_FROM", "prueba@example.org")
    monkeypatch.setenv("RECUPERACION_ORIGEN", "https://panel.example.org")
    monkeypatch.setattr(recuperacion.requests, "post", enviar)
    return enviados


def test_a15_solo_dueno_enlace_breve_un_uso(client, dueno, crear_usuario, sql, monkeypatch):
    def pedir(email):
        return client.post("/auth/recuperar", json={"email": email})
    def correo(u):
        return sql("SELECT email FROM usuarios WHERE id=%s", (u["id_usuario"],), uno=True)["email"]
    email = correo(dueno)
    assert pedir(email).status_code == 503
    enviados = correo_falso(monkeypatch)
    r = pedir(email)
    assert r.status_code == 202
    for otra in ("ausente@example.org", correo(crear_usuario(None, "admin"))):
        assert pedir(otra).json() == r.json()
    assert len(enviados) == 1 and enviados[0]["to"] == [email]
    def cambiar():
        token = enviados[-1]["text"].split("https://panel.example.org/cuenta/recuperar.html#token=")[1].split()[0]
        return client.post("/auth/restablecer", json={"token": token, "password": "Clave-prueba"})
    sql("UPDATE recuperacion_dueno SET vence_utc=UTC_TIMESTAMP() WHERE usuario_id=%s", (dueno["id_usuario"],))
    assert cambiar().status_code == 410
    pedir(email)
    assert cambiar().status_code == 200 and cambiar().status_code == 410
    assert client.get("/yo", headers=dueno["headers"]).status_code == 401
    assert client.post("/login", json={"email": email, "password": "Clave-prueba"}).status_code == 200
