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
    assert f"pytest=={instalada}" in desarrollo
    assert "pytest" not in (raiz / "requirements.txt").read_text(encoding="utf8")


def test_m18_mysql_objetivo_tls_y_suite_completa():
    flujo = (Path(__file__).parents[1] / ".github/workflows/pruebas.yml").read_text()
    assert "image: mysql:8.4\n" in flujo
    assert "--ssl-mode=VERIFY_IDENTITY" in flujo
    assert flujo.count("python -m pytest tests/ -q") == 2
    assert "SELECT VERSION()" in flujo
