"""Regresiones de seguridad sin llamadas a servicios externos."""
import runpy
import time
from unittest.mock import Mock

import jwt
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from cotizaciones import CotizacionInvalida, crear_cotizacion, leer_cotizacion
from models import (CambioPassword, LoginRequest, NegocioNuevo, PasswordDueno,
                    TokenData, validar_endpoint_push)


@pytest.mark.parametrize("valor", ["á" * 37, "a" * 70 + "🙂", "secreto\0extra"])
def test_limite_en_bytes_en_todos_los_flujos(valor):
    for modelo, campos in [
        (LoginRequest, dict(email="a@b.mx", password=valor)),
        (CambioPassword, dict(password_actual=valor, password_nueva="valida1234")),
        (CambioPassword, dict(password_actual="valida1234", password_nueva=valor)),
        (PasswordDueno, dict(password=valor)),
        (NegocioNuevo, dict(nombre="Prueba", slug="prueba", email="a@b.mx", password=valor)),
    ]:
        with pytest.raises(ValidationError) as error:
            modelo(**campos)
        assert "72 bytes" in str(error.value)
    assert PasswordDueno(password="á" * 36).password == "á" * 36


def test_claves_independientes_y_sin_relleno(_test_schema_listo, monkeypatch):
    import auth

    for clave in ("", " " * 40, "a" * 31):
        monkeypatch.setenv("SECRET_KEY", clave)
        with pytest.raises(RuntimeError):
            auth._clave_jwt()
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("COTIZACION_SECRET", "x" * 32)
    with pytest.raises(CotizacionInvalida):
        crear_cotizacion({})


def test_vence_en_el_segundo_indicado(monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "y" * 48)
    monkeypatch.setattr(time, "time", lambda: 123)
    token = crear_cotizacion({}, ttl_segundos=1)
    monkeypatch.setattr(time, "time", lambda: 124)
    with pytest.raises(CotizacionInvalida):
        leer_cotizacion(token)


def test_produccion_exige_ca_antes_de_conectar(monkeypatch):
    pool = Mock()
    monkeypatch.setattr("mysql.connector.pooling.MySQLConnectionPool", pool)
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DB_SSL_CA", "")
    with pytest.raises(RuntimeError, match="DB_SSL_CA"):
        runpy.run_module("database")
    pool.assert_not_called()


def _jwt(**cambios):
    import auth

    datos = dict(id_usuario=9, id_negocio=2, token_version=0, exp=int(time.time()) + 60)
    datos.update(cambios)
    return jwt.encode({k: v for k, v in datos.items() if v != "omitir"}, auth.SECRET_KEY, algorithm=auth.ALGORITHM)


@pytest.mark.parametrize("cambios", [
    {"exp": "omitir"}, {"exp": []}, {"exp": "7777777777"}, {"exp": 1},
    {"id_usuario": True}, {"id_usuario": 0}, {"id_negocio": "omitir"},
    {"id_negocio": False}, {"token_version": False}, {"token_version": -1},
])
def test_jwt_invalido_no_consulta_mysql(_test_schema_listo, monkeypatch, cambios):
    import auth

    conexion = Mock()
    monkeypatch.setattr(auth, "conectar_bd", conexion)
    with pytest.raises(HTTPException) as error:
        auth.get_current_user(_jwt(**cambios))
    assert error.value.status_code == 401
    conexion.assert_not_called()


@pytest.mark.parametrize("rol,negocio,version", [
    ("dueno", 7, 0), ("dueno", 2, 1), ("admin", 2, 0), ("dueno", None, 0)
])
def test_rechaza_tenant_version_o_rol_incoherentes(_test_schema_listo, monkeypatch, rol, negocio, version):
    import auth

    conexion = Mock()
    monkeypatch.setattr(auth, "conectar_bd", lambda: conexion)
    conexion.cursor.return_value.fetchone.return_value = dict(
        rol=rol, negocio_id=negocio, token_version=version, negocio_activo=1, vence_el=None)
    with pytest.raises(HTTPException) as error:
        auth.get_current_user(_jwt(id_negocio=None if negocio is None else 2))
    assert error.value.status_code == 401


def test_cambio_concurrente_no_reabre_sesion(client, app, monkeypatch):
    import auth

    usuario = TokenData(id_usuario=9, id_negocio=2, rol="dueno", token_version=3)
    monkeypatch.setitem(app.dependency_overrides, auth.get_current_user, lambda: usuario)
    conexion = Mock()
    cursor = conexion.cursor.return_value
    cursor.fetchone.return_value = {"password_hash": auth.pwd_context.hash("anterior1")}
    cursor.rowcount = 0  # La versión ya cambió mientras se verificaba la contraseña.
    monkeypatch.setattr(auth, "conectar_bd", lambda: conexion)
    respuesta = client.put("/yo/password", json={"password_actual": "anterior1", "password_nueva": "distinta1"})
    assert respuesta.status_code == 401
    assert cursor.execute.call_count == 2
    sql, params = cursor.execute.call_args.args
    assert "AND token_version = %s" in sql and params[1:] == (9, 3, "dueno", 2)
    conexion.rollback.assert_called_once()
    conexion.commit.assert_not_called()


@pytest.mark.parametrize("ruta,cuerpo", [
    ("/login", {"password": "privada"}),
    ("/auth/google", {"credential": "privada"}),
    ("/auth/google/registro", {"credential": "privada" * 4}),
    ("/publico/prueba/agendar", {"cliente_nombre": "privada"}),
    ("/publico/prueba/cotizar", {"extras_ids": ["privada"]}),
])
def test_errores_sin_cuerpo_privado_ni_cache(client, ruta, cuerpo):
    r = client.post(ruta, json=cuerpo)
    assert r.status_code == 422
    assert "privada" not in r.text
    assert all(set(error) == {"msg", "loc", "type"} for error in r.json()["detail"])
    assert r.headers["cache-control"] == "no-store, private"


@pytest.mark.parametrize("acepta,estado", [(None, 422), ("true", 422), (False, 400)])
def test_alta_requiere_aceptacion_explicita(client, monkeypatch, acepta, estado):
    import auth

    verificar = Mock()
    monkeypatch.setattr(auth, "_verificar_google", verificar)
    datos = dict(zona_horaria="America/Mexico_City", confirma_condiciones=True, condiciones_version="2026-12-29-borrador", aviso_version="2026-12-29-borrador", credential="x" * 40, nombre="Tienda", slug="tienda", whatsapp="2281112233", repetir_whatsapp="2281112233")
    if acepta is not None:
        datos["acepta_privacidad"] = acepta
    assert client.post("/auth/google/registro", json=datos).status_code == estado
    verificar.assert_not_called()


def test_cors_restringido(client):
    from main import _origenes_cors

    for origen in ("*", "http://panel.example", "https://*.example", "https://a@b.mx", "https://b.mx/path"):
        with pytest.raises(RuntimeError):
            _origenes_cors(origen, "production")
    assert _origenes_cors("https://b.mx/", "production") == ["https://b.mx"]
    cabeceras = {"Origin": "http://localhost:5500", "Access-Control-Request-Method": "PUT",
                 "Access-Control-Request-Headers": "Authorization, Content-Type"}
    r = client.options("/yo/password", headers=cabeceras)
    assert r.status_code == 200 and "access-control-allow-credentials" not in r.headers
    cabeceras["Access-Control-Request-Headers"] = "X-Inesperado"
    assert client.options("/yo/password", headers=cabeceras).status_code == 400


def test_limite_diario_comparte_mayusculas_y_separa_negocios(client, monkeypatch):
    import auth

    monkeypatch.setattr("routers.publico.LIMITE_DIARIO_AGENDAR", "1/day")
    monkeypatch.setattr(auth.limiter, "enabled", True)
    datos = dict(prestador_id=1, servicio_id=1, fecha="2030-01-01", hora="10:00",
                 cliente_nombre="Prueba", cliente_telefono="2281112233", campo_extra="bot")
    auth.limiter.reset()
    try:
        for slug, estado in [("uno", 409), ("UNO", 429), ("dos", 409), ("dós", 404)]:
            assert client.post(f"/publico/{slug}/agendar", json=datos).status_code == estado
    finally:
        auth.limiter.reset()


def test_limite_por_operacion_sin_token_en_logs(client, monkeypatch, caplog):
    import auth

    conexion = Mock()
    conexion.cursor.return_value.fetchone.return_value = None
    monkeypatch.setattr("routers.publico.conectar_bd", lambda: conexion)
    monkeypatch.setattr(auth.limiter, "enabled", True)
    auth.limiter.reset()
    try:
        for i in range(31):
            token = f"{i:032x}"
            r = client.get("/cita/" + token)
            assert r.status_code == (404 if i < 30 else 429)
        assert token not in caplog.text
    finally:
        auth.limiter.reset()


def test_push_valida_antes_de_enviar_y_no_sigue_redirecciones(_test_schema_listo, monkeypatch):
    import push

    enviar = Mock()
    monkeypatch.setattr(push.requests, "post", enviar)
    for url in ("https://otro.googleapis.com/ruta", "https://fcm.googleapis.com:8080/ruta",
                "https://usuario@fcm.googleapis.com/ruta", "https://fcm.googleapis.com/ruta#x"):
        with pytest.raises(ValueError):
            push._TransportePush.post(url)
    enviar.assert_not_called()
    for host in ("updates.push.services.mozilla.com", "web.push.apple.com", "x.notify.windows.com"):
        assert validar_endpoint_push(f"https://{host}/ruta")
    destino = "https://fcm.googleapis.com/fcm/send/prueba"
    push._TransportePush.post(destino, timeout=10)
    enviar.assert_called_once_with(destino, timeout=10, allow_redirects=False)


@pytest.mark.parametrize("rol,negocio", [("dueno", 2), ("admin", None), ("prestador", 2)])
def test_sesion_valida_con_rol_real_y_sin_cache(client, monkeypatch, rol, negocio):
    import auth

    conexion = Mock()
    monkeypatch.setattr(auth, "conectar_bd", lambda: conexion)
    conexion.cursor.return_value.fetchone.side_effect = [
        dict(rol=rol, negocio_id=negocio, token_version=1, negocio_activo=1, vence_el=None),
        dict(email="usuario@example.com", nombre_negocio="Ejemplo", slug="ejemplo", logo_url=None, publicado=1),
        dict(plan="prueba", vence_el=None, fundador_desde=None, perdido=None),
    ]
    conexion.cursor.return_value.fetchall.return_value = []
    token = auth._crear_token(negocio, 9, rol, 1)
    respuesta = client.get("/yo", headers={"Authorization": "Bearer " + token})
    assert respuesta.status_code == 200
    assert respuesta.json()["rol"] == rol
    assert bool(respuesta.json()["suscripcion"]) == (rol == "dueno")
    assert respuesta.headers["cache-control"] == "no-store, private"


@pytest.mark.parametrize("rol,horas", [("admin", 0.5), ("dueno", 720)])
def test_salir_revoca_solo_una_sesion_y_respeta_vigencia(client, negocio, crear_usuario, rol, horas):
    import auth
    import jwt
    import time

    negocio_id = negocio["id"] if rol == "dueno" else None
    cuenta = crear_usuario(negocio_id, rol)
    inicio = int(time.time())
    tokens = [auth._crear_token(negocio_id, cuenta["id_usuario"], rol, 0) for _ in range(2)]
    exp = jwt.decode(tokens[0], auth.SECRET_KEY, algorithms=[auth.ALGORITHM])["exp"]
    assert inicio + horas * 3600 <= exp <= int(time.time()) + horas * 3600
    assert tokens[0] != tokens[1]
    a, b = [{"Authorization": "Bearer " + token} for token in tokens]
    assert client.get("/yo", headers=a).status_code == 200
    assert client.post("/yo/salir", headers=a).status_code == 200
    assert client.get("/yo", headers=a).status_code == 401
    assert client.get("/yo", headers=b).status_code == 200


def test_salida_de_sesion_anterior_sin_jti(client, dueno):
    assert client.get("/yo", headers=dueno["headers"]).status_code == 200
    assert client.post("/yo/salir", headers=dueno["headers"]).status_code == 200
    assert client.get("/yo", headers=dueno["headers"]).status_code == 401


def test_b11_manual_coincide_con_sesiones(client):
    from pathlib import Path
    from auth import ACCESS_TOKEN_EXPIRE_MINUTES, ADMIN_MINUTOS

    raiz = Path(__file__).resolve().parents[1]
    ficha = (raiz / "docs/seguridad-y-operacion.md").read_text(encoding="utf8")
    ficha = ficha.split("## Ciclo de vida de JWT y sesiones")[1].split("## Rate limiting")[0]
    assert f"| Superadmin | {ADMIN_MINUTOS} minutos |" in ficha
    assert f"| Negocio | {ACCESS_TOKEN_EXPIRE_MINUTES // 1440} días |" in ficha
    assert "POST /yo/salir" in ficha and "sesiones_revocadas" in ficha and "token_version" in ficha
    aviso = "No se pudo confirmar el cierre en el servidor"
    assert aviso in ficha and aviso in (raiz / "web/js/sesion.js").read_text(encoding="utf8")
