from unittest.mock import Mock

import pytest
import requests

from esquema import VERSION
from scripts.monitor import comprobar


def test_a09_sonda_usa_mysql_y_verifica_despliegue_aparte(client, monkeypatch):
    import main
    url = "https://pruebas.invalid/salud"
    sha = "a" * 40
    monkeypatch.setenv("RENDER_GIT_COMMIT", sha)
    monkeypatch.setattr(main.app.state, "version_detectada", f"{VERSION:03}", raising=False)
    def leer(*args, **kwargs):
        assert not kwargs["allow_redirects"]
        return client.get("/salud")
    assert comprobar(url, sha, leer) == "ok"
    assert comprobar(url, "b" * 40, leer) == "revision"
    main.app.state.version_detectada = None
    assert comprobar(url, sha, leer) == "esquema"
    assert comprobar(url, obtener=leer) == "ok"
    monkeypatch.setattr(main, "conectar_bd", Mock(side_effect=RuntimeError()))
    assert comprobar(url, obtener=leer) == "mysql"
    assert comprobar(url, obtener=Mock(side_effect=requests.Timeout)) == "salud"
    with pytest.raises(ValueError):
        comprobar("https://pruebas.invalid/", obtener=leer)


def test_m22_aviso_aislado_solo_codigos(monkeypatch):
    from scripts.alertas import procesar
    enviar = Mock(return_value=Mock(status_code=200))
    monkeypatch.setattr(requests, "post", enviar)
    lineas = ["monitor=salud", "pool_sostenido=1", "operacion=volumen_reservas",
              "Recuperación no enviada", "ruta=/publico/{slug}/agendar estado=503 privado",
              "ruta=/cita/privado estado=500"] + ["ruta=/publico/{slug}/agendar estado=500"] * 3
    esperados = ["api_5xx", "correo", "pool", "reserva_fallida", "salud", "volumen_reservas"]
    assert procesar(lineas) == esperados
    enviar.assert_not_called()
    monkeypatch.setenv("ALERTAS_EMAIL", "alertas@example.org")
    procesar(lineas, enviar=True)
    assert enviar.call_args.kwargs["json"]["text"].splitlines() == esperados
    assert "privado" not in str(enviar.call_args)
    enviar.return_value.status_code = 307
    with pytest.raises(RuntimeError):
        procesar(lineas, enviar=True)
    assert enviar.call_count == 2


def test_a09_dos_fallos_seguidos_y_recuperacion_inmediata(tmp_path):
    from scripts.monitor import observar
    for fallo in ("salud", "mysql"):
        archivo = tmp_path / fallo
        estados = [fallo, "ok", fallo, fallo, fallo, "ok", "ok"]
        assert [observar(x, archivo) for x in estados] == [
            "pendiente", "ok", "pendiente", fallo, "continua", "recuperado", "ok"]


def test_m22_ventana_compartida_y_vencimientos(tmp_path, monkeypatch):
    from datetime import date, timedelta
    from scripts import alertas
    ahora = 1_800_000_000
    monkeypatch.setattr(alertas.time, "time", lambda: ahora)
    estado = tmp_path / "ventana"
    error = "ruta=/publico/{slug}/agendar estado=500 privado"
    otro = "ruta=/cita/{token} estado=503"
    assert not alertas.clasificar([error] * 2 + [otro] * 2 + [error + f" instante={ahora-600}"], estado)
    ahora += 300
    assert alertas.clasificar([error], estado) == ["api_5xx", "reserva_fallida"]
    assert not alertas.clasificar([error], estado)
    assert "privado" not in estado.read_text()
    ahora += 600
    assert not alertas.clasificar([error, "agotado=1"], estado)
    hoy = date(1970, 1, 1) + timedelta(seconds=ahora)
    assert not alertas.clasificar([], estado, hoy + timedelta(days=15), hoy + timedelta(days=31))
    assert alertas.clasificar(["alerta_login_admin operador=2", "monitor=mysql", "monitor=recuperado",
                               "respaldo=fallo"], estado, hoy + timedelta(days=14), hoy + timedelta(days=30)) == [
        "acceso_admin", "certificado", "dominio", "mysql", "recuperado", "respaldo"]


def test_m22_saturacion_real_sostenida(client, monkeypatch, caplog):
    import database
    reloj = Mock()
    monkeypatch.setattr(database, "time", reloj)
    monkeypatch.setattr(database, "db_pool", Mock(pool_size=10))
    for nombre, valor in (("_ocupadas", 0), ("_avisado", False), ("_saturado_desde", None)):
        monkeypatch.setattr(database, nombre, valor)
    reloj.monotonic.return_value = 10
    database._medir_pool(8)
    reloj.monotonic.return_value = 100
    database._medir_pool(1)
    reloj.monotonic.return_value = 159
    database._medir_pool(0)
    assert "pool_sostenido" not in caplog.text
    reloj.monotonic.return_value = 160
    database._medir_pool(0)
    database._medir_pool(-1)
    assert caplog.text.count("pool_sostenido=1") == 1


def test_a06_guia_de_emergencia_y_recuperacion_manual():
    from pathlib import Path
    guia = Path("docs/acceso.md").read_text(encoding="utf8")
    for paso in ("dos evidencias independientes", "control del nuevo buzón", "ambos canales",
                 "Desvincular", "90 días", "códigos de un solo uso", "antes de reabrir"):
        assert paso in guia
