"""Entrar con Google (el verificador de Google se simula)."""
import itertools


_n = itertools.count(1)


def _google(monkeypatch, email, sub, verificado=True, **extra):
    monkeypatch.setattr("auth._verificar_google",
                        lambda c: {"email": email, "sub": sub, "email_verified": verificado, **extra})


def _entrar(client):
    return client.post("/auth/google", json={"credential": "x" * 40})


def _usuario(sql, negocio, rol="dueno", dominio="gmail.com"):
    email = f"google{next(_n)}-{negocio['id']}@{dominio}"
    sql("INSERT INTO usuarios (negocio_id, email, password_hash, rol) VALUES (%s, %s, 'x', %s)",
        (negocio["id"], email, rol))
    return email


def test_enlaza_la_primera_vez_y_luego_entra_por_sub(client, negocio, sql, monkeypatch):
    email = _usuario(sql, negocio)
    _google(monkeypatch, email, f"sub-{negocio['id']}")
    assert _entrar(client).status_code == 200
    _google(monkeypatch, "otro@gmail.com", f"sub-{negocio['id']}")
    assert _entrar(client).status_code == 200


def test_correo_desconocido_o_sin_verificar(client, negocio, sql, monkeypatch):
    _google(monkeypatch, "nadie@gmail.com", "sub-nadie")
    assert _entrar(client).status_code == 404
    _google(monkeypatch, _usuario(sql, negocio), "sub-sv", verificado=False)
    assert _entrar(client).status_code == 401


def test_no_enlaza_admin_ni_correo_ajeno_a_google(client, negocio, sql, monkeypatch):
    _google(monkeypatch, _usuario(sql, negocio, rol="admin"), "sub-admin")
    assert _entrar(client).status_code == 404
    _google(monkeypatch, _usuario(sql, negocio, dominio="hotmail.com"), "sub-hot")
    assert _entrar(client).status_code == 404


def test_otra_cuenta_google_no_reemplaza_la_enlazada(client, negocio, sql, monkeypatch):
    email = _usuario(sql, negocio)
    _google(monkeypatch, email, f"sub-a-{negocio['id']}")
    assert _entrar(client).status_code == 200
    _google(monkeypatch, email, f"sub-b-{negocio['id']}")
    assert _entrar(client).status_code == 404


def test_credencial_invalida(client, monkeypatch):
    def falla(c):
        raise ValueError("firma")
    monkeypatch.setattr("auth._verificar_google", falla)
    assert _entrar(client).status_code == 401

def test_error_temporal_de_google_responde_503(client, monkeypatch):
    from google.auth.exceptions import GoogleAuthError

    def falla(c):
        raise GoogleAuthError("servicio no disponible")

    monkeypatch.setattr("auth._verificar_google", falla)
    respuesta = _entrar(client)
    assert respuesta.status_code == 503
    assert respuesta.headers["retry-after"] == "5"
    assert respuesta.json()["detail"] == "Google no está disponible temporalmente. Intenta de nuevo."


def test_dos_identidades_concurrentes_no_se_sobrescriben(client, negocio, sql, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    email = _usuario(sql, negocio)
    barrera = Barrier(2)

    def verificar(credential):
        barrera.wait(timeout=10)
        return {
            "email": email,
            "sub": "sub-concurrente-a" if credential.endswith("a") else "sub-concurrente-b",
            "email_verified": True,
        }

    monkeypatch.setattr("auth._verificar_google", verificar)

    def entrar(credential):
        return client.post("/auth/google", json={"credential": "x" * 39 + credential})

    with ThreadPoolExecutor(max_workers=2) as pool:
        respuestas = list(pool.map(entrar, ("a", "b")))

    assert sorted(r.status_code for r in respuestas) == [200, 404]
    vinculado = sql("SELECT google_sub FROM usuarios WHERE email = %s", (email,), uno=True)
    assert vinculado["google_sub"] in {"sub-concurrente-a", "sub-concurrente-b"}
