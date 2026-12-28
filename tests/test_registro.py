"""Registro con Google (el verificador se simula)."""


def _registrar(client, monkeypatch, email="nuevo@gmail.com", **cambios):
    monkeypatch.setattr("auth._verificar_google",
                        lambda c: {"email": email, "sub": "s-" + email, "email_verified": True})
    datos = {"zona_horaria": "America/Mexico_City", "credential": "x" * 40, "acepta_privacidad": True, "aviso_version": "2026-12-24", "nombre": "El Filo", "slug": "nuevo-filo", "whatsapp": "2281112233", **cambios}
    datos.setdefault("repetir_whatsapp", datos["whatsapp"])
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
        "zona_horaria": "America/Mexico_City", "credential": "x" * 40, "acepta_privacidad": True, "aviso_version": "2026-12-24", "nombre": "El Filo", "slug": "nuevo-filo",
        "whatsapp": "2281112233", "repetir_whatsapp": "2281112233"
    })
    assert respuesta.status_code == 503
    assert respuesta.headers["retry-after"] == "5"
    assert respuesta.json()["detail"] == "Google no está disponible temporalmente. Intenta de nuevo."


def test_version_aceptada_y_fecha_del_servidor(client, sql, monkeypatch):
    antes = sql("SELECT UTC_TIMESTAMP() AS hora", uno=True)["hora"]
    r = _registrar(client, monkeypatch, email="aviso@gmail.com", slug="aviso", whatsapp="2281112239",
                   aviso_aceptado_utc="1990-01-01")
    assert r.status_code == 200
    fila = sql("SELECT aviso_version, aviso_aceptado_utc, UTC_TIMESTAMP() AS ahora FROM usuarios "
               "WHERE email='aviso@gmail.com'", uno=True)
    assert fila["aviso_version"] == "2026-12-24"
    assert antes <= fila["aviso_aceptado_utc"] <= fila["ahora"]


def test_aviso_obsoleto_no_registra_negocio(client, sql, monkeypatch):
    r = _registrar(client, monkeypatch, email="viejo@gmail.com", slug="viejo", whatsapp="2281112240",
                   aviso_version="2025-01-01")
    assert r.status_code == 409
    assert not sql("SELECT id FROM negocios WHERE slug='viejo'")


def test_aviso_publicado_y_enlazado():
    from pathlib import Path
    web = Path(__file__).parents[1] / "web"
    for nombre in ["cita.html", "js/registro.js"]:
        assert 'href="/privacidad.html' in (web / nombre).read_text(encoding="utf8")
    assert "2026-12-24" in (web / "privacidad.html").read_text(encoding="utf8")


def test_direcciones_reservadas_coinciden_en_api_pages_y_reservas():
    import json
    import re
    from pathlib import Path
    import pytest
    from models import NegocioNuevo, SLUGS_RESERVADOS

    raiz = Path(__file__).resolve().parents[1]
    for archivo in ("functions/[slug].js", "web/js/cita.js"):
        lista = re.search(r"RESERVADOS = (\[.*?\]);", (raiz / archivo).read_text(encoding="utf8"), re.S)
        assert set(json.loads(lista[1])) == SLUGS_RESERVADOS
    for slug in "cuenta vendor icons www agenda citas caja paginas mail app".split():
        with pytest.raises(ValueError, match="reservada"):
            NegocioNuevo._validar_slug(slug.upper())
