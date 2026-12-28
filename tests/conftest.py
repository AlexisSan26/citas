"""Base local desechable para las pruebas de integración de Agenda Ya."""
import itertools
import os
import re
import sys
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
load_dotenv()

HOST = os.getenv("TEST_DB_HOST", "127.0.0.1")
if HOST not in {"127.0.0.1", "localhost", "::1"}:
    raise RuntimeError("TEST_DB_HOST debe apuntar a un MySQL local aislado.")

SOURCE_SCHEMA = os.getenv("TEST_SOURCE_SCHEMA")
TEST_SCHEMA = os.getenv("TEST_DB_NAME", f"citas_test_{uuid4().hex[:12]}")
if not re.fullmatch(r"citas_test(?:_[a-z0-9_]{1,52})?", TEST_SCHEMA):
    raise RuntimeError("TEST_DB_NAME debe ser citas_test o empezar con citas_test_.")
if SOURCE_SCHEMA is not None and (
        not re.fullmatch(r"[A-Za-z0-9_]{1,64}", SOURCE_SCHEMA)
        or SOURCE_SCHEMA.lower() == TEST_SCHEMA):
    raise RuntimeError("TEST_SOURCE_SCHEMA debe ser un nombre válido distinto del esquema de pruebas.")

os.environ.update(
    DB_NAME=TEST_SCHEMA, DB_HOST=HOST,
    DB_PORT=os.getenv("TEST_DB_PORT", "3306"),
    DB_USER=os.getenv("TEST_DB_USER", "root"),
    DB_PASSWORD=os.getenv("TEST_DB_PASSWORD", ""),
    DB_SSL_CA=os.getenv("TEST_DB_SSL_CA", ""), ENV="development", DB_POOL_SIZE="8",
    TURNSTILE_SECRET_KEY="", TURNSTILE_SITE_KEY="", TURNSTILE_HOSTNAME="", RESERVAS_UMBRAL="5",
    RESEND_API_KEY="", RESEND_FROM="", RECUPERACION_ORIGEN="", ADMIN_TOTP_KEY="",
    SECRET_KEY="clave-solo-para-tests-no-usar-en-produccion",
    ALLOWED_ORIGINS="", VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="",
    VAPID_SUBJECT="", URL_PUBLICA="", COTIZACION_SECRET="", TELEFONOS_BLOQUEADOS="",
)


def _conexion_admin():
    import mysql.connector

    return mysql.connector.connect(host=HOST, port=int(os.environ["DB_PORT"]),
                                   user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                                   connection_timeout=5)


def _definiciones_tablas(cur):
    if SOURCE_SCHEMA is None:
        archivo = Path(__file__).parent / "fixtures" / "esquema_mysql.sql"
        return [sql.strip() for sql in archivo.read_text(encoding="utf-8").split(";") if sql.strip()]

    cur.execute(f"SHOW FULL TABLES FROM `{SOURCE_SCHEMA}` WHERE Table_type = 'BASE TABLE'")
    tablas = [nombre for nombre, _tipo in cur.fetchall()]
    if not tablas:
        raise RuntimeError(f"El esquema de referencia {SOURCE_SCHEMA} no contiene tablas.")
    sentencias = []
    for nombre in tablas:
        tabla = nombre.replace("`", "``")
        cur.execute(f"SHOW CREATE TABLE `{SOURCE_SCHEMA}`.`{tabla}`")
        sentencias.append(cur.fetchone()[1])
    return sentencias


@pytest.fixture(scope="session")
def _test_schema_listo():
    creado = False
    try:
        with _conexion_admin() as conn, conn.cursor() as cur:
            definiciones = _definiciones_tablas(cur)
            # CREATE sin IF NOT EXISTS: si el nombre está ocupado, nunca se borra ese esquema.
            cur.execute(f"CREATE DATABASE `{TEST_SCHEMA}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            creado = True
            conn.database = TEST_SCHEMA
            # Cargar definiciones de un esquema vacío sin depender del orden de las FK.
            # Las pruebas usan conexiones nuevas con las comprobaciones activas.
            cur.execute("SET SESSION FOREIGN_KEY_CHECKS = 0")
            for sentencia in definiciones:
                cur.execute(sentencia)
            cur.execute("SET SESSION FOREIGN_KEY_CHECKS = 1")
        yield
    finally:
        if creado and os.getenv("KEEP_TEST_DB") != "1":
            with _conexion_admin() as conn, conn.cursor() as cur:
                cur.execute(f"DROP DATABASE `{TEST_SCHEMA}`")


@pytest.fixture(scope="session")
def app(_test_schema_listo):
    """Import tardío a propósito: database.py arma su pool en cuanto se importa."""
    from main import app as fastapi_app
    from auth import limiter
    limiter.enabled = False
    return fastapi_app


@pytest.fixture(scope="session")
def client(app):
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c


def _sql(query: str, params=(), uno=False):
    from database import conectar_bd
    conexion = conectar_bd()
    cursor = conexion.cursor(dictionary=True)
    try:
        cursor.execute(query, params)
        if cursor.with_rows:
            return cursor.fetchone() if uno else cursor.fetchall()
        conexion.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        conexion.close()


@pytest.fixture
def sql(_test_schema_listo):
    """sql("SELECT ...", params, uno=True) para revisar la base desde un test."""
    return _sql


def _crear_negocio(slug: str, activo: int = 1, vence_el=None) -> dict:
    """Negocio con 2 prestadores (Luis hace todo, Mario solo corte),
    servicios de 30 y 60 min, y horario de 09:00 a 21:00 los 7 días."""
    # La migración 010 hace único el WhatsApp globalmente; cada tenant de prueba
    # recibe un número determinista distinto para conservar el aislamiento entre tests.
    sufijo = int(slug.rsplit("-", 1)[-1])
    whatsapp = f"522281{sufijo:06d}"
    id_negocio = _sql(
        "INSERT INTO negocios (nombre, slug, whatsapp, activo, vence_el) VALUES (%s, %s, %s, %s, %s)",
        (f"Negocio {slug}", slug, whatsapp, activo, vence_el)
    )
    luis = _sql("INSERT INTO prestadores (negocio_id, nombre) VALUES (%s, 'Luis')", (id_negocio,))
    mario = _sql("INSERT INTO prestadores (negocio_id, nombre) VALUES (%s, 'Mario')", (id_negocio,))
    corte = _sql("INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES (%s, 'Corte', 150, 30)",
                 (id_negocio,))
    combo = _sql("INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES (%s, 'Corte + barba', 220, 60)",
                 (id_negocio,))
    for p, s in ((luis, corte), (luis, combo), (mario, corte)):
        _sql("INSERT INTO prestador_servicios (negocio_id, prestador_id, servicio_id) VALUES (%s, %s, %s)", (id_negocio, p, s))
    for p in (luis, mario):
        for dia in range(7):
            _sql("INSERT INTO horarios (prestador_id, dia_semana, hora_inicio, hora_fin) "
                 "VALUES (%s, %s, '09:00:00', '21:00:00')", (p, dia))
    return {"id": id_negocio, "slug": slug, "luis": luis, "mario": mario, "corte": corte, "combo": combo}


_slugs = itertools.count(1)


@pytest.fixture
def crear_negocio(_test_schema_listo):
    """Fábrica: crear_negocio(activo=1, vence_el=None) -> dict con ids del negocio."""
    def _fabrica(activo: int = 1, vence_el=None) -> dict:
        return _crear_negocio(f"test-{next(_slugs)}", activo, vence_el)

    return _fabrica


@pytest.fixture
def negocio(client, crear_negocio):
    return crear_negocio()


@pytest.fixture
def fecha_futura():
    """Pasado mañana (hora de México): siempre en el futuro y dentro del horario."""
    from disponibilidad import ahora_mx
    return (ahora_mx().date() + timedelta(days=2)).isoformat()


# ─── Usuarios del panel ───────────────────────────────────────────────────────
def _crear_usuario(id_negocio, rol: str = "dueno") -> dict:
    """Usuario directo por SQL y su JWT armado a mano (no hace falta pasar por /login)."""
    from auth import SECRET_KEY, ALGORITHM
    import jwt
    from datetime import datetime, timezone

    email = f"u{next(_slugs)}@test.local"
    id_usuario = _sql("INSERT INTO usuarios (negocio_id, email, password_hash, rol) VALUES (%s, %s, %s, %s)",
                      (id_negocio, email, "$2b$12$hashfalsoparatest0000000000000000000000000000000000", rol))
    token_version = _sql("SELECT token_version FROM usuarios WHERE id = %s", (id_usuario,), uno=True)["token_version"]
    token = jwt.encode(
        {"id_negocio": id_negocio, "id_usuario": id_usuario, "rol": rol, "token_version": token_version,
         "iat": datetime.now(tz=timezone.utc),
         "exp": datetime.now(tz=timezone.utc) + timedelta(minutes=30 if rol == "admin" else 60)},
        SECRET_KEY, algorithm=ALGORITHM,
    )
    return {"id_usuario": id_usuario, "headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture
def crear_usuario(_test_schema_listo):
    """Fábrica: crear_usuario(id_negocio, rol="dueno") -> dict con headers."""
    return _crear_usuario


@pytest.fixture
def dueno(negocio):
    """Dueño del fixture `negocio`."""
    return _crear_usuario(negocio["id"])
