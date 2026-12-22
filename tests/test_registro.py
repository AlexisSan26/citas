"""Registro con Google (el verificador se simula)."""


def _registrar(client, monkeypatch, email="nuevo@gmail.com", **cambios):
    monkeypatch.setattr("auth._verificar_google",
                        lambda c: {"email": email, "sub": "s-" + email, "email_verified": True})
    datos = {"credential": "x" * 40, "acepta_privacidad": True, "nombre": "El Filo", "slug": "nuevo-filo", "whatsapp": "2281112233", **cambios}
    return client.post("/auth/google/registro", json=datos)


def test_registro_en_prueba_y_sin_repetir(client, sql, monkeypatch):
    r = _registrar(client, monkeypatch)
    assert r.status_code == 200, r.text
    yo = client.get("/yo", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert yo.json()["slug"] == "nuevo-filo"
    assert sql("SELECT plan FROM negocios WHERE slug = 'nuevo-filo'", uno=True)["plan"] == "prueba"
    assert _registrar(client, monkeypatch, "otro@gmail.com", slug="otro-filo").status_code == 409


def test_campo_trampa(client, monkeypatch):
    assert _registrar(client, monkeypatch, web="bot").status_code == 400

def test_registro_rechaza_whatsapp_de_otro_negocio(client, monkeypatch):
    primero = _registrar(client, monkeypatch, "primero@gmail.com", slug="primero", whatsapp="2282223333")
    assert primero.status_code == 200, primero.text
    segundo = _registrar(client, monkeypatch, "segundo@gmail.com", slug="segundo", whatsapp="2282223333")
    assert segundo.status_code == 409, segundo.text


def test_registro_error_temporal_de_google_responde_503(client, monkeypatch):
    from google.auth.exceptions import GoogleAuthError

    def falla(c):
        raise GoogleAuthError("servicio no disponible")

    monkeypatch.setattr("auth._verificar_google", falla)
    respuesta = client.post("/auth/google/registro", json={
        "credential": "x" * 40, "acepta_privacidad": True, "nombre": "El Filo", "slug": "nuevo-filo",
        "whatsapp": "2281112233"
    })
    assert respuesta.status_code == 503
    assert respuesta.headers["retry-after"] == "5"
    assert respuesta.json()["detail"] == "Google no está disponible temporalmente. Intenta de nuevo."
