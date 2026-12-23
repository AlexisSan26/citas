"""Comprueba Uvicorn en modo producción con el MySQL local de la suite."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest


REPO = Path(__file__).resolve().parents[1]
ORIGEN = "https://agenda.example.test"
PUERTO_UVICORN = re.compile(r"Uvicorn running on http://127\.0\.0\.1:(\d+)\b")


@pytest.fixture
def ca_mysql_pruebas():
    valor = os.getenv("TEST_DB_SSL_CA")
    if not valor:
        pytest.skip("Configura TEST_DB_SSL_CA para comprobar el arranque con TLS.")
    ca = Path(valor).resolve()
    if not ca.is_file():
        pytest.fail("TEST_DB_SSL_CA debe apuntar a la CA del MySQL local.")
    return ca


def _esperar_puerto(proceso, registro):
    limite = time.monotonic() + 25
    while proceso.poll() is None and time.monotonic() < limite:
        coincidencia = PUERTO_UVICORN.search(registro.read_text(encoding="utf-8"))
        if coincidencia:
            return int(coincidencia[1])
        time.sleep(0.05)
    pytest.fail(f"Uvicorn no arrancó en el plazo previsto.\n{registro.read_text(encoding='utf-8')}")


@pytest.fixture
def api_produccion_local(ca_mysql_pruebas, tmp_path, request):
    # Crear el esquema solo cuando la prueba de TLS está habilitada.
    request.getfixturevalue("_test_schema_listo")
    registro = tmp_path / "uvicorn.log"
    entorno = dict(os.environ, ENV="production", DB_SSL_CA=str(ca_mysql_pruebas),
                   ALLOWED_ORIGINS=ORIGEN, PYTHONIOENCODING="utf-8")
    comando = [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "0"]
    with registro.open("wb") as salida, subprocess.Popen(
        comando, cwd=REPO, env=entorno, stdout=salida, stderr=subprocess.STDOUT
    ) as proceso:
        try:
            puerto = _esperar_puerto(proceso, registro)
            with httpx.Client(base_url=f"http://127.0.0.1:{puerto}", timeout=5, trust_env=False) as api:
                yield api
        finally:
            proceso.terminate()
            try:
                proceso.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait()


def test_arranque_uvicorn_con_mysql_tls_y_perfil_de_produccion(api_produccion_local):
    api = api_produccion_local
    assert api.get("/").status_code == 200
    salud = api.get("/salud", headers={"Origin": ORIGEN})
    assert salud.status_code == 200
    assert salud.json() == {"estado": "ok"}
    assert salud.headers["access-control-allow-origin"] == ORIGEN
    assert salud.headers["x-content-type-options"] == "nosniff"
    assert re.fullmatch(r"[a-f0-9]{32}", salud.headers["x-request-id"])

    preflight = api.options("/panel/agenda", headers={
        "Origin": ORIGEN,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    })
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGEN

    origen_local = api.get("/salud", headers={"Origin": "http://localhost:5500"})
    assert origen_local.status_code == 200
    assert "access-control-allow-origin" not in origen_local.headers
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        assert api.get(ruta).status_code == 404
