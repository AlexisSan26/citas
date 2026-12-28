import pytest


def test_a16_verifica_estructura_real_y_rechaza_deriva(app, monkeypatch):
    from database import conectar_bd
    import esquema

    with conectar_bd() as conexion:
        evidencia = esquema.verificar(conexion)
        assert evidencia["version"] == f"{esquema.VERSION:03}" and len(evidencia["migraciones"]) == esquema.VERSION
        assert esquema.huella(esquema.referencia_arranque()) == evidencia["sha256"]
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
    monkeypatch.setenv("COTIZACION_SECRET", "x" * 32)
    monkeypatch.setattr(main, "verificar_arranque", incompleto)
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


def test_m20_instalacion_no_cambia_base_ni_inserta_demos():
    import re
    from esquema import DB
    sql = (DB / "fase1_citas.sql").read_text()
    assert not re.search(r"(?im)^\s*INSERT\b", sql)
    assert "INSERT INTO negocios" in (DB / "demo.sql").read_text()
    for archivo in [DB / "fase1_citas.sql", *(DB / "migraciones").glob("*.sql")]:
        assert not re.search(r"(?im)^\s*(USE\b|CREATE DATABASE)", archivo.read_text()), archivo


def test_m20_rechaza_destino_distinto_o_no_vacio(app):
    from database import conectar_bd
    from db.instalar import validar_destino

    with conectar_bd() as conexion:
        with pytest.raises(RuntimeError, match="destino"):
            validar_destino(conexion, "otra_base")
        with pytest.raises(RuntimeError, match="vacía"):
            validar_destino(conexion, conexion.database)


def test_a16_arranca_con_esquema_ampliado_pero_cli_exige_coincidencia(app, monkeypatch, caplog):
    import logging
    from fastapi.testclient import TestClient
    from database import conectar_bd
    import esquema
    import main

    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setenv("COTIZACION_SECRET", "x" * 32)
    with conectar_bd() as conexion:
        datos = esquema.estructura(conexion)
        datos["tablas"].append(("nueva", "InnoDB"))
        datos["indices"].append(("citas", "idx_nuevo", 1, 1, "estado", None, "A", "YES"))
        datos["columnas"].append(("citas", "nueva", "int", "YES", None, "", "", None))
        monkeypatch.setattr(esquema, "estructura", lambda _: datos)
        with pytest.raises(RuntimeError, match="incompatible"):
            esquema.verificar(conexion)
    with caplog.at_level(logging.WARNING, logger="esquema"), TestClient(app) as cliente:
        assert cliente.get("/salud").status_code == 200
    assert "compatible" in caplog.text


def test_a16_minimos_de_arranque_y_cotejamientos(app, monkeypatch, caplog):
    from copy import deepcopy
    from database import conectar_bd
    import esquema

    with conectar_bd() as conexion:
        original = esquema.estructura(conexion)
        datos = deepcopy(original)
        monkeypatch.setattr(esquema, "estructura", lambda _: datos)
        assert esquema.verificar_arranque(conexion)["version"] == f"{esquema.VERSION:03}"

        def cambiar_columna(tabla, nombre, **cambios):
            filas = datos["columnas"]
            for i, fila in enumerate(filas):
                if fila[:2] == (tabla, nombre):
                    filas[i] = (*fila[:2], cambios.get("tipo", fila[2]), *fila[3:7],
                                cambios.get("cotejamiento", fila[7]))
                    return
            pytest.fail("Falta la columna de prueba")

        cambiar_columna("negocios", "nombre", tipo="varchar(150)", cotejamiento="utf8mb4_0900_ai_ci")
        datos["indices"] = [fila for fila in datos["indices"] if not fila[2]]
        datos["columnas"] = [fila for fila in datos["columnas"] if tuple(fila[:2]) != ("usuarios", "creado_en")]
        assert esquema.verificar_arranque(conexion)["version"] is None
        assert "compatible" in caplog.text
        with pytest.raises(RuntimeError):
            esquema.verificar(conexion)
        for clave in [("negocios", "creado_en"), ("citas", "creada_en")]:
            datos = deepcopy(original)
            datos["columnas"] = [fila for fila in datos["columnas"] if tuple(fila[:2]) != clave]
            with pytest.raises(RuntimeError, match="incompatible"):
                esquema.verificar_arranque(conexion)
        for grupo in datos:
            datos = deepcopy(original)
            if grupo == "indices":
                datos[grupo] = [fila for fila in datos[grupo] if fila[1] != "uq_citas_slot"]
            else:
                datos[grupo].pop()
            with pytest.raises(RuntimeError, match="incompatible"):
                esquema.verificar_arranque(conexion)

        for tabla, columna, cambio in [
            ("citas", "hora_inicio", {"tipo": "date"}),
            ("negocios", "nombre", {"cotejamiento": "latin1_swedish_ci"}),
            ("usuarios", "email", {"cotejamiento": "utf8mb4_bin"}),
            ("sesiones_revocadas", "sesion", {"cotejamiento": "ascii_general_ci"}),
        ]:
            datos = deepcopy(original)
            cambiar_columna(tabla, columna, **cambio)
            with pytest.raises(RuntimeError, match="incompatible"):
                esquema.verificar_arranque(conexion)

        datos = deepcopy(original)
        datos["columnas"].append(("citas", "obligatoria", "int", "NO", None, "", "", None))
        with pytest.raises(RuntimeError, match="incompatible"):
            esquema.verificar_arranque(conexion)


def test_a16_version_posterior_requiere_compatibilidad(app, monkeypatch, tmp_path, caplog):
    import json
    from database import conectar_bd
    import esquema

    with conectar_bd() as conexion:
        datos = esquema.estructura(conexion)
        datos["tablas"].append(("futura", "InnoDB"))
        versiones = json.loads((esquema.DB / "esquemas.json").read_text())
        versiones["estructuras"][f"{esquema.VERSION + 1:03}"] = esquema.huella(datos)
        (tmp_path / "esquemas.json").write_text(json.dumps(versiones))
        (tmp_path / f"estructura_{esquema.VERSION:03}.json").write_text(json.dumps(esquema.referencia_arranque()))
        monkeypatch.setattr(esquema, "DB", tmp_path)
        monkeypatch.setattr(esquema, "estructura", lambda _: datos)
        assert esquema.verificar_arranque(conexion)["version"] == f"{esquema.VERSION + 1:03}"
        assert f"{esquema.VERSION + 1:03}" in caplog.text
        datos["indices"].append(("citas", "uq_citas_slot", 0, 4, "id", None, "A", "YES"))
        with pytest.raises(RuntimeError, match="indices"):
            esquema.verificar_arranque(conexion)


def test_a16_sin_conexion_no_declara_la_api_lista(app, monkeypatch):
    from fastapi.testclient import TestClient
    from mysql.connector.errors import OperationalError
    import main

    def sin_conexion():
        raise OperationalError("MySQL no disponible")

    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setenv("COTIZACION_SECRET", "x" * 32)
    monkeypatch.setattr(main, "conectar_bd", sin_conexion)
    with pytest.raises(OperationalError, match="MySQL no disponible"):
        with TestClient(app):
            pass
