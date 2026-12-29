from pathlib import Path

import pytest

import contactos
from scripts import sincronizar_contactos as sync


def test_contactos_estaticos_y_ventas_independientes(monkeypatch):
    portada = (sync.WEB / "index.html").read_text(encoding="utf8")
    aviso = (sync.WEB / "privacidad.html").read_text(encoding="utf8")
    assert sync.generar("index.html", portada) == portada
    assert sync.generar("privacidad.html", aviso) == aviso
    assert f"https://wa.me/{contactos.VENTAS}" in portada
    privacidad = aviso
    nombre = f"cuenta/condiciones-{sync.CONDICIONES}.html"
    soporte = (sync.WEB / nombre).read_text("utf8")
    assert sync.generar(nombre, soporte) == soporte
    assert nombre in privacidad and "Condiciones del servicio</h1>" in soporte
    assert f"mailto:{contactos.PRIVACIDAD}" in privacidad
    assert contactos.numero(contactos.WHATSAPP_PRIVACIDAD) in privacidad
    assert f"https://wa.me/{contactos.WHATSAPP_PRIVACIDAD}" in privacidad
    assert f"mailto:{contactos.SOPORTE}" in soporte
    assert f"https://wa.me/{contactos.WHATSAPP_SOPORTE}" in soporte
    monkeypatch.setattr(sync, "VENTAS", "525500000000")
    assert "https://wa.me/525500000000" in sync.generar("index.html", portada)
    assert sync.generar("privacidad.html", aviso) == aviso
    for ruta in ("auth.py", "web/js/auth.js", "suscripciones.py"):
        texto = (sync.WEB.parent / ruta).read_text("utf8")
        assert contactos.VENTAS not in texto
        assert contactos.numero(contactos.VENTAS) not in texto


def test_destinos_tecnicos_y_privados(monkeypatch):
    monkeypatch.delenv("VAPID_SUBJECT", raising=False)
    assert contactos.asunto_push() == "mailto:" + contactos.TECNICO
    assert "soporte@example.com" in Path("generar_vapid.py").read_text("utf8")
    for valor in ("mailto:push@example.com", "https://example.com/contacto"):
        monkeypatch.setenv("VAPID_SUBJECT", valor)
        assert contactos.asunto_push() == valor
    for valor in ("https://", "http://example.com", "sin-arroba", "a@example.org\nBcc:b@example.org"):
        monkeypatch.setenv("VAPID_SUBJECT", valor)
        with pytest.raises(ValueError):
            contactos.validar()
    monkeypatch.delenv("VAPID_SUBJECT")
    monkeypatch.setenv("ALERTAS_EMAIL", "sin-arroba")
    with pytest.raises(ValueError):
        contactos.validar()
    with pytest.raises(ValueError):
        contactos.numero("5255")


def test_b09_ventas_y_administracion_sin_publicar_destinos_privados(monkeypatch):
    portada = (sync.WEB / "index.html").read_text(encoding="utf8")
    monkeypatch.setattr(sync, "CORREO_VENTAS", "ventas@example.org")
    monkeypatch.setenv("ADMINISTRACION_EMAIL", "administracion@example.org")
    monkeypatch.delenv("ALERTAS_EMAIL", raising=False)
    contactos.validar()
    with pytest.raises(ValueError):
        contactos.validar(exigir_privados=True)
    monkeypatch.setenv("ALERTAS_EMAIL", "alertas@example.org")
    contactos.validar(exigir_privados=True)
    cambio = sync.generar("index.html", portada)
    assert 'data-ventas href="mailto:ventas@example.org"' in cambio
    assert f'data-general href="mailto:{contactos.GENERAL}"' in cambio
    assert "administracion@example.org" not in cambio and "alertas@example.org" not in cambio
