"""M18: el mismo job debe validar los cambios antes de integrar en main."""
from pathlib import Path


def test_ci_sin_excepciones_para_main():
    flujo = (Path(__file__).parents[1] / ".github/workflows/pruebas.yml").read_text(encoding="utf8")
    assert "  pull_request:" in flujo
    assert "  push:" in flujo and "  workflow_dispatch:" in flujo
    tarea = flujo.split("  pruebas:", 1)[1]
    assert "if:" not in tarea and "continue-on-error:" not in tarea
    for paso in ("GRANT ALL ON agendaci.*", "python -m db.instalar --base agendaci", "TEST_SOURCE_SCHEMA=agendaci",
                 "TEST_DB_SSL_CA=", "ALTER INSTANCE RELOAD TLS", "pytest tests/ -q",
                 "tests/navegador.py", "tests/navegador_api.py", "node --test tests/*.mjs"):
        assert paso in tarea
    assert tarea.index("python -m db.instalar") < tarea.index("TEST_SOURCE_SCHEMA=agendaci")
    assert tarea.index("TEST_DB_SSL_CA=") < tarea.index("pytest tests/ -q")
    assert tarea.index("TEST_SOURCE_SCHEMA=agendaci") < tarea.rindex("pytest tests/ -q")


def test_b06_pytest_actualizado_solo_en_desarrollo():
    from importlib.metadata import version
    from packaging.version import Version

    raiz = Path(__file__).parents[1]
    desarrollo = (raiz / "requirements-dev.txt").read_text(encoding="utf8").splitlines()
    instalada = version("pytest")
    assert Version(instalada) >= Version("9.0.3")
    assert f"pytest=={instalada}" in [linea.split(" ")[0] for linea in desarrollo]
    assert "pytest" not in (raiz / "requirements.txt").read_text(encoding="utf8")


def test_m18_mysql_objetivo_tls_y_suite_completa():
    flujo = (Path(__file__).parents[1] / ".github/workflows/pruebas.yml").read_text()
    assert "image: mysql:8.4\n" in flujo
    assert "--ssl-mode=VERIFY_IDENTITY" in flujo
    assert flujo.count("python -m pytest tests/ -q") == 2
    assert "SELECT VERSION()" in flujo


def test_m21_dependencias_transitivas_con_hashes_y_auditoria():
    import re
    raiz = Path(__file__).parents[1]
    grupos = []
    for nombre in ("requirements", "requirements-dev"):
        texto = (raiz / (nombre + ".txt")).read_text().replace("\\\n", " ")
        paquetes = {}
        for linea in texto.splitlines():
            if not linea.strip() or linea.startswith("#"):
                continue
            paquete, separador, resto = linea.partition("--hash=")
            assert separador
            paquete = paquete.strip()
            hashes = (separador + resto).split()
            assert "==" in paquete and hashes
            assert all(re.fullmatch(r"--hash=sha256:[a-f0-9]{64}", h) for h in hashes)
            paquetes[paquete.split("==")[0]] = paquete
        for dep in (raiz / (nombre + ".in")).read_text().splitlines():
            if dep and not dep.startswith("-r"):
                assert re.sub(r"\[.*?\]", "", dep).lower() in paquetes.values()
        grupos.append(paquetes)
    assert grupos[0].items() <= grupos[1].items()
    assert {"starlette", "cryptography", "anyio"} <= grupos[0].keys()
    tarea = (raiz / ".github/workflows/pruebas.yml").read_text()
    assert "pip install --require-hashes" in tarea and "python -m scripts.auditar_dependencias" in tarea


def test_m21_excepciones_por_version_con_caducidad():
    from datetime import date
    import pytest
    from scripts.auditar_dependencias import revisar

    informe = {"dependencies": [{"name": "ejemplo", "version": "1", "vulns": [
        {"id": "AVISO", "fix_versions": []}]}]}
    clave = "ejemplo==1 AVISO"
    excepciones = {clave: {"motivo": "Solo prueba", "vence": "2030-01-02"}}
    hoy = date(2030, 1, 1)
    assert revisar(informe, {}, hoy) == [clave]
    assert not revisar(informe, excepciones, hoy)
    with pytest.raises(ValueError):
        revisar(informe, excepciones, date(2030, 1, 2))
    informe["dependencies"][0]["vulns"][0]["fix_versions"] = ["2"]
    assert revisar(informe, excepciones, hoy) == [clave]


def test_m21_colorama_solo_en_windows():
    import sys
    from importlib.metadata import version
    from packaging.requirements import Requirement

    raiz = Path(__file__).parents[1]
    lineas = (raiz / "requirements-dev.txt").read_text().splitlines()
    [linea] = [s for s in lineas if s.startswith("colorama==")]
    paquete = Requirement(linea.split("\\")[0].strip())
    assert str(paquete.marker) == 'sys_platform == "win32"'
    assert paquete.marker.evaluate({"sys_platform": "win32"})
    assert not paquete.marker.evaluate({"sys_platform": "linux"})
    if sys.platform == "win32":
        import colorama
        assert version("colorama") in paquete.specifier
        assert colorama.__version__ == version("colorama")


def test_m28_regresion_no_revela_valores(capsys):
    from scripts.calidad import comprobar
    caso = {"type": "sintético", "hashed_secret": "h" * 30, "secret_value": "x" * 30}
    base = [("ejemplo", caso["type"], caso["hashed_secret"])]
    assert comprobar({"ejemplo": [caso]}, base) == 0
    assert comprobar({"otro": [caso]}, base) == 1
    salida = capsys.readouterr().err
    assert "otro" in salida and "x" * 30 not in salida and "h" * 30 not in salida
    flujo = (Path(__file__).parents[1] / ".github/workflows/pruebas.yml").read_text()
    assert "python -m scripts.calidad" in flujo and "ruff check" in flujo
