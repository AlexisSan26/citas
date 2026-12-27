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


def test_a10_activacion_segura_replay_respaldo_y_revocacion(client, crear_usuario, dueno, negocio, sql, monkeypatch, caplog):
    import auth
    import base64
    import jwt
    import logging
    import time
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives.hashes import SHA1
    from cryptography.hazmat.primitives.twofactor.totp import TOTP
    caplog.set_level(logging.INFO, logger="seguridad")
    admin = crear_usuario(None, "admin")
    uid = admin["id_usuario"]
    password = "clave-sintetica"
    sql("UPDATE usuarios SET password_hash=%s WHERE id=%s", (auth.pwd_context.hash(password), uid))
    email = sql("SELECT email FROM usuarios WHERE id=%s", (uid,), uno=True)["email"]
    def entrar(codigo=""):
        return client.post("/login", json=dict(email=email, password=password, codigo=codigo))
    def preparar(h):
        return client.post("/admin/factor/preparar", headers=h, json=dict(password=password))
    h = admin["headers"]
    assert preparar(h).status_code == 503 and entrar().status_code == 200
    assert preparar(dueno["headers"]).status_code == 403
    assert client.put(f"/admin/negocios/{negocio['id']}/password", headers=h, json=dict(password=password)).status_code == 404
    monkeypatch.setenv("ADMIN_TOTP_KEY", Fernet.generate_key().decode())
    datos = preparar(h).json()
    secreto = base64.b32decode(datos["secreto"])
    app = TOTP(secreto, 6, SHA1(), 30)
    codigo = app.generate(int(time.time())).decode()
    def confirmar(guardados):
        return client.post("/admin/factor/confirmar", headers=h, json=dict(alta=datos["alta"], codigo=codigo, guardados=guardados))
    assert confirmar(False).status_code == 400 and entrar().status_code == 200
    assert confirmar(True).status_code == 200
    assert client.get("/admin/negocios", headers=h).status_code == 401
    assert entrar().status_code == entrar(codigo).status_code == 401
    assert entrar(app.generate(int(time.time()) + 30).decode()).status_code == 200
    fila = sql("SELECT * FROM factor_admin WHERE usuario_id=%s", (uid,), uno=True)
    respaldo = datos["respaldos"][0]
    assert secreto not in fila["secreto"] and respaldo not in fila["respaldos"]
    monkeypatch.delenv("ADMIN_TOTP_KEY")
    token = entrar(respaldo).json()["access_token"]
    assert entrar(respaldo).status_code == 401
    cab = {"Authorization": "Bearer " + token}
    ruta = f"/admin/negocios/{negocio['id']}/activo"
    assert client.put(ruta, headers=cab, json=dict(activo=True)).status_code == 200
    assert f"operador={uid} negocio={negocio['id']}" in caplog.text
    claims = jwt.decode(token, auth.SECRET_KEY, algorithms=["HS256"])
    claims["mfa"] -= 301
    cab["Authorization"] = "Bearer " + jwt.encode(claims, auth.SECRET_KEY, algorithm="HS256")
    assert client.put(ruta, headers=cab, json=dict(activo=False)).status_code == 401
    assert respaldo not in caplog.text and datos["secreto"] not in caplog.text


def test_m14_dos_procesos_y_caducidad(client, sql, monkeypatch, caplog):
    from limites import VentanasMySQL, huella
    import auth
    a, b = VentanasMySQL(), VentanasMySQL()
    clave = "identidad-de-prueba"
    assert a.incr(clave, 60) == 1
    assert b.incr(clave, 60) == 2
    sql("UPDATE limites_acceso SET vence=0 WHERE clave=%s", (huella(clave),))
    assert b.incr(clave, 60) == 1
    monkeypatch.setattr(auth.limiter, "enabled", True)
    auth.limiter.reset()
    try:
        for _ in range(6):
            r = client.post("/auth/recuperar", json={"email": "privado@example.org"},
                            headers={"X-Forwarded-For": "192.0.2." + str(_)})
        assert r.status_code == 429
        assert "rechazo_429 ruta=/auth/recuperar" in caplog.text
        assert "privado@example.org" not in caplog.text and "192.0.2." not in caplog.text
    finally:
        auth.limiter.reset()


def test_m31_esperas_compartidas_y_acotadas(client, crear_usuario, dueno, sql, monkeypatch, caplog):
    import auth
    import limites
    monkeypatch.setattr(auth.limiter, "enabled", True)
    auth.limiter.reset()
    admin = crear_usuario(None, "admin")
    uid = admin["id_usuario"]
    clave = limites.huella(f"login:id:{uid}")
    def correo(u):
        return sql("SELECT email FROM usuarios WHERE id=%s", (u["id_usuario"],), uno=True)["email"]
    email = correo(admin)
    monkeypatch.setattr(auth.pwd_context, "verify", lambda p, h: p == "correcta")
    def entrar(nombre, password="incorrecta"):
        return client.post("/login", json=dict(email=nombre, password=password))
    for nombre in (email, "ausente@example.org"):
        for i in range(3):
            monkeypatch.setattr(auth, "_ip_cliente", lambda r: f"192.0.2.{i+1}")
            assert entrar(nombre.upper()).status_code == 401
        r = entrar(nombre)
        assert r.status_code == 429 and int(r.headers["Retry-After"]) in (1, 2)
    assert "alerta_login_admin" in caplog.text and email not in caplog.text
    assert entrar(correo(dueno), "correcta").status_code == 200
    for n, pausa in [(3, 4), (25, 60)]:
        sql("UPDATE limites_acceso SET esperar_hasta=0, cantidad=%s WHERE clave=%s", (n, clave))
        assert entrar(email).status_code == 401
        assert pausa - 1 <= limites.espera_login(clave) <= pausa
    sql("UPDATE limites_acceso SET esperar_hasta=0 WHERE clave=%s", (clave,))
    assert entrar(email, "correcta").status_code == 200
    assert not sql("SELECT * FROM limites_acceso WHERE clave=%s", (clave,), uno=True)


def test_m13_admin_anterior_no_sigue_ocho_horas(client, crear_usuario):
    import auth
    import jwt
    admin = crear_usuario(None, 'admin')
    datos = jwt.decode(admin["headers"]["Authorization"].split()[1], auth.SECRET_KEY, algorithms=["HS256"])
    datos["exp"] = datos.pop("iat") + 8 * 3600
    token = jwt.encode(datos, auth.SECRET_KEY, algorithm="HS256")
    assert client.get("/admin/negocios", headers={"Authorization": "Bearer " + token}).status_code == 401


def test_m32_transporte_https_y_css_versionadas(client):
    from pathlib import Path
    import re
    assert "Strict-Transport-Security" not in client.get("/", headers={"X-Forwarded-Proto": "https"}).headers
    assert client.get("https://testserver/").headers["Strict-Transport-Security"] == "max-age=300"
    web = Path(__file__).resolve().parents[1] / "web"
    for nombre in ("admin", "panel", "cita", "cuenta/activar", "cuenta/recuperar"):
        html = (web / (nombre + ".html")).read_text(encoding="utf-8")
        enlaces = re.findall(r'<link [^>]*cdn\.jsdelivr\.net[^>]*>', html)
        assert enlaces
        for enlace in enlaces:
            assert 'crossorigin="anonymous"' in enlace
            assert re.search(r'integrity="sha384-[a-zA-Z0-9+/]{64}"', enlace)
