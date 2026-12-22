"""
Fixtures compartidas (mismo esquema que Caja Rápida).

CÓMO FUNCIONA:
1. Clona la ESTRUCTURA de tablas (sin datos) desde tu base local `citas`
   hacia un schema nuevo y vacío llamado `citas_test`.
2. Cada test crea su propio negocio de prueba por SQL (prestadores, servicios,
   horarios) y usa la API real vía TestClient para agendar, cancelar, etc.
3. Al terminar, borra `citas_test` (a menos que pongas KEEP_TEST_DB=1).

NO TOCA Aiven: si el host apunta a Aiven, los tests se niegan a correr.
"""
import os
import sys
import itertools
from pathlib import Path
from datetime import timedelta
import pytest
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

load_dotenv()

# Las variables TEST_DB_* (opcionales) apuntan a tu MySQL local sin tocar el .env
# que usa la app contra Aiven.
for _var in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD"):
    if os.getenv(f"TEST_{_var}"):
        os.environ[_var] = os.environ[f"TEST_{_var}"]

if "aivencloud" in (os.getenv("DB_HOST") or ""):
    raise RuntimeError(
        "Los tests NO deben correr contra Aiven (la base es compartida con Caja Rápida).\n"
        "Agrega a tu .env los datos de tu MySQL local:\n"
        "TEST_DB_HOST=localhost\nTEST_DB_PORT=3306\nTEST_DB_USER=root\nTEST_DB_PASSWORD=tu_password"
    )

SOURCE_SCHEMA = os.getenv("TEST_SOURCE_SCHEMA", "citas")
TEST_SCHEMA = os.getenv("TEST_DB_NAME", "citas_test")

os.environ["DB_NAME"] = TEST_SCHEMA
os.environ["DB_SSL_CA"] = ""   # el certificado de Aiven no sirve para el MySQL local
os.environ.setdefault("ENV", "development")
os.environ.setdefault("SECRET_KEY", os.getenv("SECRET_KEY") or "clave-solo-para-tests-no-usar-en-produccion")


def _conexion_admin():
    """Conexión SIN schema fija, para crear/borrar el schema de prueba."""
    import mysql.connector
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )


@pytest.fixture(scope="session")
def _test_schema_listo():
    conn = _conexion_admin()
    cur = conn.cursor()
    try:
        cur.execute(f"SHOW DATABASES LIKE '{SOURCE_SCHEMA}'")
        if not cur.fetchone():
            raise RuntimeError(
                f"No encontré el schema '{SOURCE_SCHEMA}' en tu MySQL local.\n"
                f"Corre ahí db/fase1_citas.sql y las migraciones de db/migraciones/,\n"
                f"o pon el nombre real en tu .env: TEST_SOURCE_SCHEMA=nombre_del_schema"
            )
        cur.execute(f"DROP DATABASE IF EXISTS `{TEST_SCHEMA}`")
        cur.execute(f"CREATE DATABASE `{TEST_SCHEMA}`")
        cur.execute(f"SHOW FULL TABLES FROM `{SOURCE_SCHEMA}` WHERE Table_type = 'BASE TABLE'")
        for tabla, _tipo in cur.fetchall():
            cur.execute(f"CREATE TABLE `{TEST_SCHEMA}`.`{tabla}` LIKE `{SOURCE_SCHEMA}`.`{tabla}`")

        # MySQL CREATE TABLE ... LIKE no copia las claves foráneas. Reponer
        # explícitamente las dos FK compuestas de la migración 008 en el schema
        # aislado para que las pruebas validen la integridad multi-tenant real.
        cur.execute(f"""
            ALTER TABLE `{TEST_SCHEMA}`.citas
              ADD CONSTRAINT fk_test_citas_negocio_prestador
                FOREIGN KEY (negocio_id, prestador_id)
                REFERENCES `{TEST_SCHEMA}`.prestadores (negocio_id, id),
              ADD CONSTRAINT fk_test_citas_negocio_servicio
                FOREIGN KEY (negocio_id, servicio_id)
                REFERENCES `{TEST_SCHEMA}`.servicios (negocio_id, id)
        """)
        cur.execute(f"""
            ALTER TABLE `{TEST_SCHEMA}`.prestador_servicios
              ADD CONSTRAINT fk_test_ps_negocio_prestador
                FOREIGN KEY (negocio_id, prestador_id)
                REFERENCES `{TEST_SCHEMA}`.prestadores (negocio_id, id)
                ON DELETE CASCADE,
              ADD CONSTRAINT fk_test_ps_negocio_servicio
                FOREIGN KEY (negocio_id, servicio_id)
                REFERENCES `{TEST_SCHEMA}`.servicios (negocio_id, id)
                ON DELETE CASCADE
        """)
        cur.execute(f"""
            ALTER TABLE `{TEST_SCHEMA}`.servicios
              ADD CONSTRAINT fk_test_servicios_padre
                FOREIGN KEY (negocio_id, padre_id)
                REFERENCES `{TEST_SCHEMA}`.servicios (negocio_id, id)
        """)
        cur.execute(f"""
            ALTER TABLE `{TEST_SCHEMA}`.servicio_extras
              ADD CONSTRAINT fk_test_extras_servicio
                FOREIGN KEY (negocio_id, servicio_id)
                REFERENCES `{TEST_SCHEMA}`.servicios (negocio_id, id)
        """)
        cur.execute(f"""
            ALTER TABLE `{TEST_SCHEMA}`.cita_extras
              ADD CONSTRAINT fk_test_cita_extras_cita
                FOREIGN KEY (negocio_id, cita_id)
                REFERENCES `{TEST_SCHEMA}`.citas (negocio_id, id),
              ADD CONSTRAINT fk_test_cita_extras_extra
                FOREIGN KEY (negocio_id, extra_id)
                REFERENCES `{TEST_SCHEMA}`.servicio_extras (negocio_id, id)
        """)
        cur.execute(f"""
            ALTER TABLE `{TEST_SCHEMA}`.push_suscripciones
              ADD CONSTRAINT fk_test_push_negocio_usuario
                FOREIGN KEY (negocio_id, usuario_id)
                REFERENCES `{TEST_SCHEMA}`.usuarios (negocio_id, id)
                ON DELETE CASCADE
        """)
        conn.commit()
    finally:
        cur.close()
        conn.close()

    yield

    if os.getenv("KEEP_TEST_DB") != "1":
        conn = _conexion_admin()
        cur = conn.cursor()
        cur.execute(f"DROP DATABASE IF EXISTS `{TEST_SCHEMA}`")
        conn.commit()
        cur.close()
        conn.close()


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
def sql():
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
def crear_negocio():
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
         "exp": datetime.now(tz=timezone.utc) + timedelta(hours=1)},
        SECRET_KEY, algorithm=ALGORITHM,
    )
    return {"id_usuario": id_usuario, "headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture
def crear_usuario():
    """Fábrica: crear_usuario(id_negocio, rol="dueno") -> dict con headers."""
    return _crear_usuario


@pytest.fixture
def dueno(negocio):
    """Dueño del fixture `negocio`."""
    return _crear_usuario(negocio["id"])