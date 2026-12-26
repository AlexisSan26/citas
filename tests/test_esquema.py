import pytest


def test_a16_verifica_estructura_real_y_rechaza_deriva(app, monkeypatch):
    from database import conectar_bd
    import esquema

    with conectar_bd() as conexion:
        evidencia = esquema.verificar(conexion)
        assert evidencia["version"] == "018" and len(evidencia["migraciones"]) == 18
        assert evidencia["verificado_utc"] and len(evidencia["sha256"]) == 64
        with pytest.raises(RuntimeError, match="Requiere 014"):
            esquema.verificar(conexion, 14)
        datos = esquema.estructura(conexion)
        monkeypatch.setattr(esquema, "estructura", lambda _: datos)
        for grupo in datos.values():
            fila = grupo.pop()
            with pytest.raises(RuntimeError, match="incompatible"):
                esquema.verificar(conexion)
            grupo.append(fila)


def test_a16_impide_arranque_si_falta_esquema(app, monkeypatch):
    from fastapi.testclient import TestClient
    import main

    def incompleto(conexion):
        raise RuntimeError("Esquema incompatible")

    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setattr(main, "verificar", incompleto, raising=False)
    with pytest.raises(RuntimeError, match="incompatible"):
        with TestClient(app):
            pass


def test_m19_guias_comparten_inventario_vigente():
    from db.inventario import DESTINO, RAIZ, inventario
    from esquema import VERSION

    assert DESTINO.read_text() == inventario()
    for guia in ("README.md", "docs/base-de-datos.md", "docs/preparacion-produccion.md"):
        texto = (RAIZ / guia).read_text()
        assert "migraciones.md)" in texto and f"{VERSION:03}" in texto
