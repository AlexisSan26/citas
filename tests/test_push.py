"""Avisos push: suscripción del dueño y aviso cuando un cliente agenda."""
import json
from datetime import date
import pytest
from pywebpush import WebPushException

# `push` se importa dentro de las pruebas: database.py arma su pool al importarse (ver conftest.py).

ENDPOINT = "https://fcm.googleapis.com/fcm/send/dispositivo-de-prueba-1"
LLAVES = {"p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7DkM",
          "auth": "tBHItJI5svbpez7KI4CCXg"}


@pytest.fixture(autouse=True)
def limpiar_suscripciones_entre_pruebas(sql):
    """Cada prueba parte sin endpoints push de otros negocios o casos anteriores."""
    sql("DELETE FROM push_suscripciones")


@pytest.fixture
def push_activo(app, monkeypatch):
    """Llaves de mentira y envío falso: los tests nunca mandan avisos de verdad."""
    import push
    monkeypatch.setenv("VAPID_PUBLIC_KEY", "clave-publica-de-prueba")
    monkeypatch.setenv("VAPID_PRIVATE_KEY", "clave-privada-de-prueba")
    enviados = []

    def falso(**kwargs):
        enviados.append(kwargs)

    monkeypatch.setattr(push, "webpush", falso)
    return enviados


def _suscribir(client, headers, endpoint=ENDPOINT):
    return client.post("/panel/push/suscribir", json={"endpoint": endpoint, "keys": LLAVES}, headers=headers)


def _cita_publica(client, negocio, fecha):
    return client.post(f"/publico/{negocio['slug']}/agendar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha, "hora": "10:00",
        "cliente_nombre": "Juan Pérez", "cliente_telefono": "2281234567"})


def test_clave_publica(client, dueno, monkeypatch):
    monkeypatch.delenv("VAPID_PUBLIC_KEY", raising=False)
    assert client.get("/panel/push/clave", headers=dueno["headers"]).status_code == 503
    monkeypatch.setenv("VAPID_PUBLIC_KEY", "abc")
    assert client.get("/panel/push/clave", headers=dueno["headers"]).json() == {"clave": "abc"}


def test_suscribir_no_duplica_y_desuscribir(client, negocio, dueno, sql):
    h = dueno["headers"]
    assert _suscribir(client, h).status_code == 200
    assert _suscribir(client, h).status_code == 200   # mismo dispositivo otra vez
    filas = sql("SELECT negocio_id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,))
    assert [f["negocio_id"] for f in filas] == [negocio["id"]]
    assert client.post("/panel/push/desuscribir", json={"endpoint": ENDPOINT}, headers=h).status_code == 200
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,)) == []


def test_endpoint_no_permitido(client, dueno):
    for malo in ("http://fcm.googleapis.com/fcm/send/x" + "a" * 10,      # sin https
                 "https://servidor-interno.local/aviso" + "a" * 10,      # dominio que no es de un navegador
                 "https://127.0.0.1:8000/" + "a" * 10):
        assert _suscribir(client, dueno["headers"], malo).status_code == 422


def test_un_dueno_no_quita_avisos_de_otro_negocio(client, dueno, crear_negocio, crear_usuario, sql):
    assert _suscribir(client, dueno["headers"]).status_code == 200
    otro = crear_usuario(crear_negocio()["id"])["headers"]
    client.post("/panel/push/desuscribir", json={"endpoint": ENDPOINT}, headers=otro)
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,))   # sigue ahí

def test_un_dueno_no_quita_suscripcion_de_otro_usuario_del_mismo_negocio(
        client, negocio, dueno, crear_usuario, sql):
    assert _suscribir(client, dueno["headers"]).status_code == 200
    otro_dueno = crear_usuario(negocio["id"])
    respuesta = client.post(
        "/panel/push/desuscribir",
        json={"endpoint": ENDPOINT},
        headers=otro_dueno["headers"],
    )
    assert respuesta.status_code == 200
    fila = sql(
        "SELECT negocio_id, usuario_id FROM push_suscripciones WHERE endpoint = %s",
        (ENDPOINT,), uno=True,
    )
    assert fila["negocio_id"] == negocio["id"]
    assert fila["usuario_id"] == dueno["id_usuario"]


def test_un_dueno_no_puede_reclamar_endpoint_push_de_otro_negocio(
        client, negocio, dueno, crear_negocio, crear_usuario, sql):
    assert _suscribir(client, dueno["headers"]).status_code == 200
    otro_negocio = crear_negocio()
    otro_dueno = crear_usuario(otro_negocio["id"])
    respuesta = _suscribir(client, otro_dueno["headers"])
    assert respuesta.status_code == 409
    fila = sql("SELECT negocio_id, usuario_id FROM push_suscripciones WHERE endpoint = %s",
               (ENDPOINT,), uno=True)
    assert fila["negocio_id"] == negocio["id"]
    assert fila["usuario_id"] == dueno["id_usuario"]


def _comprobar_aviso(aviso, titulo, fecha, slug):
    assert set(aviso) == {"titulo", "cuerpo", "url"}
    assert aviso["titulo"] == titulo and aviso["url"] == f"/{slug}"
    assert "Corte" in aviso["cuerpo"]
    assert f" {date.fromisoformat(fecha).day} " in aviso["cuerpo"]
    for privado in ("Juan", "Pérez", "Luis", "2281234567"):
        assert privado not in aviso["cuerpo"]


def test_agendar_avisa_al_dueno(client, negocio, dueno, fecha_futura, push_activo, sql):
    _suscribir(client, dueno["headers"])
    assert _cita_publica(client, negocio, fecha_futura).status_code == 200
    assert len(push_activo) == 1
    assert push_activo[0]["subscription_info"]["endpoint"] == ENDPOINT
    aviso = json.loads(push_activo[0]["data"])
    _comprobar_aviso(aviso, "Nueva cita", fecha_futura, negocio["slug"])
    assert "10:00 am" in aviso["cuerpo"]


def test_aviso_solo_al_negocio_de_la_cita(client, negocio, dueno, crear_negocio, crear_usuario,
                                          fecha_futura, push_activo):
    otro = crear_usuario(crear_negocio()["id"])["headers"]
    _suscribir(client, otro, "https://fcm.googleapis.com/fcm/send/dispositivo-de-otro-negocio")
    assert _cita_publica(client, negocio, fecha_futura).status_code == 200
    assert push_activo == []


def test_sin_llaves_no_avisa_ni_falla(client, negocio, dueno, fecha_futura, monkeypatch):
    monkeypatch.delenv("VAPID_PRIVATE_KEY", raising=False)
    _suscribir(client, dueno["headers"])
    assert _cita_publica(client, negocio, fecha_futura).status_code == 200


def test_si_el_aviso_falla_la_cita_queda_guardada(client, negocio, dueno, fecha_futura, push_activo,
                                                  monkeypatch, sql):
    import push

    def roto(**kwargs):
        raise RuntimeError("sin internet")
    monkeypatch.setattr(push, "webpush", roto)
    _suscribir(client, dueno["headers"])
    r = _cita_publica(client, negocio, fecha_futura)
    assert r.status_code == 200
    assert sql("SELECT id FROM citas WHERE token = %s", (r.json()["token"],))


def test_dispositivo_caducado_se_borra(client, negocio, dueno, fecha_futura, push_activo, monkeypatch, sql):
    import push

    class Respuesta:
        status_code = 410
        text = "Gone"

    def caducado(**kwargs):
        raise WebPushException("Push failed: 410", response=Respuesta())
    monkeypatch.setattr(push, "webpush", caducado)
    _suscribir(client, dueno["headers"])
    assert _cita_publica(client, negocio, fecha_futura).status_code == 200
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,)) == []




def test_asunto_sin_mailto_se_corrige(client, negocio, dueno, fecha_futura, push_activo, monkeypatch):
    monkeypatch.setenv("VAPID_SUBJECT", "dueno@correo.com")     # error común: olvidar el mailto:
    _suscribir(client, dueno["headers"])
    assert _cita_publica(client, negocio, fecha_futura).status_code == 200
    assert push_activo[0]["vapid_claims"]["sub"] == "mailto:dueno@correo.com"




def test_cancelar_avisa_al_dueno(client, negocio, dueno, fecha_futura, push_activo):
    _suscribir(client, dueno["headers"])
    token = _cita_publica(client, negocio, fecha_futura).json()["token"]
    assert client.post(f"/cita/{token}/cancelar").status_code == 200
    assert len(push_activo) == 2                       # la cita nueva y la cancelación
    aviso = json.loads(push_activo[1]["data"])
    _comprobar_aviso(aviso, "Cita cancelada", fecha_futura, negocio["slug"])
    assert "10:00 am" in aviso["cuerpo"]


def test_reprogramar_avisa_hora_anterior_y_nueva(client, negocio, dueno, fecha_futura, push_activo):
    _suscribir(client, dueno["headers"])
    token = _cita_publica(client, negocio, fecha_futura).json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "14:00"})
    assert r.status_code == 200
    aviso = json.loads(push_activo[1]["data"])
    _comprobar_aviso(aviso, "Cita reprogramada", fecha_futura, negocio["slug"])
    assert "10:00 am" in aviso["cuerpo"] and "2:00 pm" in aviso["cuerpo"]


def test_aviso_de_cancelar_no_se_manda_si_la_cita_no_se_pudo_cancelar(client, negocio, dueno, fecha_futura,
                                                                       push_activo):
    _suscribir(client, dueno["headers"])
    token = _cita_publica(client, negocio, fecha_futura).json()["token"]
    client.post(f"/cita/{token}/cancelar")
    assert client.post(f"/cita/{token}/cancelar").status_code == 409   # ya estaba cancelada
    assert len(push_activo) == 2                                      # sin aviso repetido




def test_cambiar_password_borra_los_avisos_del_usuario(client, negocio, dueno, sql):
    from auth import pwd_context
    sql("UPDATE usuarios SET password_hash = %s WHERE id = %s",
        (pwd_context.hash("vieja123"), dueno["id_usuario"]))
    assert _suscribir(client, dueno["headers"]).status_code == 200
    r = client.put("/yo/password", json={"password_actual": "vieja123", "password_nueva": "nueva456"},
                   headers=dueno["headers"])
    assert r.status_code == 200, r.text
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,)) == []


def test_password_incorrecta_no_borra_los_avisos(client, negocio, dueno, sql):
    from auth import pwd_context
    sql("UPDATE usuarios SET password_hash = %s WHERE id = %s",
        (pwd_context.hash("vieja123"), dueno["id_usuario"]))
    assert _suscribir(client, dueno["headers"]).status_code == 200
    r = client.put("/yo/password", json={"password_actual": "equivocada1", "password_nueva": "nueva456"},
                   headers=dueno["headers"])
    assert r.status_code == 400
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,))   # sigue ahí

def test_mysql_protege_el_tenant_de_la_suscripcion_y_borra_en_cascada(
        negocio, crear_negocio, crear_usuario, sql):
    from mysql.connector.errors import IntegrityError

    usuario = crear_usuario(negocio["id"])["id_usuario"]
    otro_negocio = crear_negocio()["id"]
    insertar = """
        INSERT INTO push_suscripciones (negocio_id, usuario_id, endpoint, p256dh, auth)
        VALUES (%s, %s, %s, 'llave-de-prueba', 'auth-de-prueba')
    """
    with pytest.raises(IntegrityError) as error:
        sql(insertar, (otro_negocio, usuario, ENDPOINT))
    assert error.value.errno == 1452

    sql(insertar, (negocio["id"], usuario, ENDPOINT))
    with pytest.raises(IntegrityError) as error:
        sql("UPDATE push_suscripciones SET negocio_id = %s WHERE endpoint = %s", (otro_negocio, ENDPOINT))
    assert error.value.errno == 1452

    sql("DELETE FROM usuarios WHERE id = %s", (usuario,))
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (ENDPOINT,), uno=True) is None


def test_avisos_con_extras_sin_datos_del_cliente(client, negocio, dueno, fecha_futura, push_activo, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "s" * 48)
    _suscribir(client, dueno["headers"])
    ids = [sql("INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
               "VALUES (%s, %s, %s, 25, 15)", (negocio["id"], negocio["corte"], extra))
           for extra in ("Cejas", "Peinado")]
    base = f"/publico/{negocio['slug']}"
    seleccion = dict(prestador_id=negocio["luis"], servicio_id=negocio["corte"])
    cotizacion = client.post(base + "/cotizar", json=dict(seleccion, extras_ids=ids)).json()
    cita = client.post(base + "/agendar", json=dict(
        seleccion, cotizacion_token=cotizacion["cotizacion_token"], fecha=fecha_futura,
        hora="10:00", cliente_nombre="Juan Pérez", cliente_telefono="2281234567")).json()
    ruta = "/cita/" + cita["token"]
    assert client.post(ruta + "/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "14:00"}).status_code == 200
    assert client.post(ruta + "/cancelar").status_code == 200
    assert len(push_activo) == 3
    for envio, titulo in zip(push_activo, ("Nueva cita", "Cita reprogramada", "Cita cancelada")):
        aviso = json.loads(envio["data"])
        _comprobar_aviso(aviso, titulo, fecha_futura, negocio["slug"])
        assert "Cejas" in aviso["cuerpo"] and "Peinado" in aviso["cuerpo"]
        assert cita["token"] not in envio["data"]


def test_detalle_push_con_veinte_extras_largos(app):
    from push import _detalle

    cita = {"servicio": "Corte", "extras": [{"nombre": "a" * 100}] * 20}
    assert _detalle(cita).count(" + ") == 20
    cita["extras"] = [{"nombre": "💈" * 100}] * 20
    texto = _detalle(cita)
    assert len(texto.encode("utf-8")) <= 3000 and texto.endswith("…")


def test_m11_prueba_solo_para_dispositivo_propio(client, dueno, crear_usuario, crear_negocio, push_activo, monkeypatch, caplog):
    import push
    from types import SimpleNamespace
    def probar(u):
        return client.post("/panel/push/probar", json={"endpoint": ENDPOINT}, headers=u["headers"])
    assert _suscribir(client, dueno["headers"]).json()["configurado"]
    assert probar(crear_usuario(crear_negocio()["id"])).status_code == 404
    assert not push_activo
    def enviar(**kwargs):
        push_activo.append(kwargs)
        return SimpleNamespace(status_code=201)
    monkeypatch.setattr(push, "webpush", enviar)
    assert "aceptó" in probar(dueno).json()["mensaje"]
    assert len(push_activo) == 1 and push_activo[0]["subscription_info"]["endpoint"] == ENDPOINT
    assert json.loads(push_activo[0]["data"])["titulo"] == "Agenda Ya"
    monkeypatch.setattr(push, "webpush", lambda **kw: SimpleNamespace(status_code=410))
    assert probar(dueno).status_code == 410
    assert probar(dueno).status_code == 404
    assert "Prueba push fallida" in caplog.text and ENDPOINT not in caplog.text
