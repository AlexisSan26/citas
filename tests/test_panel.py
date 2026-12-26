"""
Tests del panel del dueño (Fase 3): agenda, estados, recordatorios, servicios,
prestadores, horarios, bloqueos, apariencia, roles y aislamiento entre negocios.
"""
from urllib.parse import unquote
import pytest
from mysql.connector import Error as MySQLError, IntegrityError


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _agendar(client, n, fecha, hora, servicio=None, nombre="Ana López"):
    r = client.post(f"/publico/{n['slug']}/agendar", json={
        "prestador_id": n["luis"], "servicio_id": servicio or n["corte"], "fecha": fecha,
        "hora": hora, "cliente_nombre": nombre, "cliente_telefono": "2281112233"})
    assert r.status_code == 200, r.text
    return r.json()


def _id_cita(sql, token):
    return sql("SELECT id FROM citas WHERE token = %s", (token,), uno=True)["id"]


# ─── Roles ────────────────────────────────────────────────────────────────────
def test_sin_token_401(client):
    assert client.get("/panel/agenda").status_code == 401


def test_token_basura_expirado_o_de_otra_firma_dan_401(client, dueno):
    from datetime import datetime, timedelta, timezone
    import jwt
    from auth import SECRET_KEY, ALGORITHM
    datos = jwt.decode(dueno["headers"]["Authorization"].split()[1], SECRET_KEY, algorithms=[ALGORITHM])
    expirado = jwt.encode({**datos, "exp": datetime.now(tz=timezone.utc) - timedelta(minutes=1)},
                          SECRET_KEY, algorithm=ALGORITHM)
    ajeno = jwt.encode(datos, "otra-clave-de-prueba-distinta-de-32-bytes", algorithm=ALGORITHM)
    for token in ("basura", expirado, ajeno):
        r = client.get("/panel/agenda", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401, token


@pytest.mark.parametrize("rol", ["admin", "prestador"])
def test_solo_el_dueno_entra_al_panel(client, negocio, crear_usuario, rol):
    usuario = crear_usuario(None if rol == "admin" else negocio["id"], rol)
    assert client.get("/panel/agenda", headers=usuario["headers"]).status_code == 403



def test_claim_rol_del_jwt_no_permite_escalar_a_admin(client, dueno):
    import jwt
    from auth import SECRET_KEY, ALGORITHM

    token_original = dueno["headers"]["Authorization"].split()[1]
    payload = jwt.decode(token_original, SECRET_KEY, algorithms=[ALGORITHM])
    payload["rol"] = "admin"
    token_alterado = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    respuesta = client.get("/admin/negocios", headers={"Authorization": f"Bearer {token_alterado}"})
    assert respuesta.status_code == 403


def test_claim_negocio_del_jwt_no_puede_cambiar_de_tenant(client, dueno, crear_negocio):
    import jwt
    from auth import SECRET_KEY, ALGORITHM

    otro_negocio = crear_negocio()
    token_original = dueno["headers"]["Authorization"].split()[1]
    payload = jwt.decode(token_original, SECRET_KEY, algorithms=[ALGORITHM])
    payload["id_negocio"] = otro_negocio["id"]
    token_alterado = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    respuesta = client.get("/panel/agenda", headers={"Authorization": f"Bearer {token_alterado}"})
    assert respuesta.status_code == 401


# ─── Agenda y estados ─────────────────────────────────────────────────────────
def test_agenda_muestra_las_citas_del_dia(client, negocio, dueno, fecha_futura):
    _agendar(client, negocio, fecha_futura, "11:00")
    _agendar(client, negocio, fecha_futura, "10:00", nombre="Beto")
    r = client.get("/panel/agenda", params={"fecha": fecha_futura}, headers=dueno["headers"])
    assert r.status_code == 200, r.text
    citas = r.json()
    assert [c["hora_inicio"] for c in citas] == ["10:00", "11:00"]
    assert citas[0]["cliente_telefono"] == "2281112233" and citas[0]["prestador"] == "Luis"


def test_cancelar_desde_el_panel_libera_la_hora(client, negocio, dueno, fecha_futura, sql):
    token = _agendar(client, negocio, fecha_futura, "12:00")["token"]
    id_cita = _id_cita(sql, token)
    r = client.put(f"/panel/citas/{id_cita}/estado", json={"estado": "cancelada"}, headers=dueno["headers"])
    assert r.status_code == 200, r.text
    _agendar(client, negocio, fecha_futura, "12:00", nombre="Otro cliente")
    # una cancelada no se revive
    r = client.put(f"/panel/citas/{id_cita}/estado", json={"estado": "completada"}, headers=dueno["headers"])
    assert r.status_code == 409


def test_error_al_confirmar_cambio_de_estado_hace_rollback(client, negocio, dueno, fecha_futura, sql, monkeypatch):
    """Un fallo al confirmar no debe dejar la cita cancelada parcialmente."""
    import routers.panel as panel

    token = _agendar(client, negocio, fecha_futura, "12:30")["token"]
    id_cita = _id_cita(sql, token)
    conectar_real = panel.conectar_bd
    rollbacks = []

    class ConexionFallaCommit:
        def __init__(self):
            self.real = conectar_real()

        def cursor(self, *args, **kwargs):
            return self.real.cursor(*args, **kwargs)

        def commit(self):
            raise RuntimeError("fallo inducido antes del commit")

        def rollback(self):
            rollbacks.append(True)
            return self.real.rollback()

        def close(self):
            return self.real.close()

    monkeypatch.setattr(panel, "conectar_bd", ConexionFallaCommit)
    respuesta = client.put(
        f"/panel/citas/{id_cita}/estado",
        json={"estado": "cancelada"},
        headers=dueno["headers"],
    )

    assert respuesta.status_code == 500
    assert rollbacks
    assert sql("SELECT estado FROM citas WHERE id = %s", (id_cita,), uno=True)["estado"] == "activa"


def test_error_al_crear_bloqueo_hace_rollback(client, negocio, dueno, fecha_futura, sql, monkeypatch):
    """Un fallo al confirmar no debe dejar un bloqueo parcial."""
    import routers.panel as panel

    conectar_real = panel.conectar_bd
    rollbacks = []

    class ConexionFallaCommit:
        def __init__(self):
            self.real = conectar_real()

        def cursor(self, *args, **kwargs):
            return self.real.cursor(*args, **kwargs)

        def start_transaction(self, *args, **kwargs):
            return self.real.start_transaction(*args, **kwargs)

        def commit(self):
            raise RuntimeError("fallo inducido antes del commit")

        def rollback(self):
            rollbacks.append(True)
            return self.real.rollback()

        def close(self):
            return self.real.close()

    monkeypatch.setattr(panel, "conectar_bd", ConexionFallaCommit)
    respuesta = client.post("/panel/bloqueos", headers=dueno["headers"], json={
        "prestador_id": negocio["luis"],
        "inicio": f"{fecha_futura}T10:00",
        "fin": f"{fecha_futura}T11:00",
        "motivo": "Prueba de rollback",
    })

    assert respuesta.status_code == 500
    assert rollbacks
    assert sql("SELECT COUNT(*) AS n FROM bloqueos WHERE prestador_id = %s AND motivo = %s",
               (negocio["luis"], "Prueba de rollback"), uno=True)["n"] == 0


def test_error_al_actualizar_servicio_hace_rollback(client, negocio, dueno, sql, monkeypatch):
    """Si falla el commit, el catálogo debe conservar los valores anteriores."""
    import routers.panel as panel

    antes = sql("SELECT nombre, precio, duracion_min, activo FROM servicios WHERE id = %s",
                (negocio["corte"],), uno=True)
    conectar_real = panel.conectar_bd
    rollbacks = []

    class ConexionFallaCommit:
        def __init__(self):
            self.real = conectar_real()

        def cursor(self, *args, **kwargs):
            return self.real.cursor(*args, **kwargs)

        def start_transaction(self, *args, **kwargs):
            return self.real.start_transaction(*args, **kwargs)

        def commit(self):
            raise RuntimeError("fallo inducido antes del commit")

        def rollback(self):
            rollbacks.append(True)
            return self.real.rollback()

        def close(self):
            return self.real.close()

    monkeypatch.setattr(panel, "conectar_bd", ConexionFallaCommit)
    respuesta = client.put(
        f"/panel/servicios/{negocio['corte']}",
        headers=dueno["headers"],
        json={"nombre": "Cambio no persistente", "precio": 999, "duracion_min": 60, "activo": False},
    )

    despues = sql("SELECT nombre, precio, duracion_min, activo FROM servicios WHERE id = %s",
                  (negocio["corte"],), uno=True)
    assert respuesta.status_code == 500
    assert rollbacks
    assert despues == antes


def test_no_se_marca_completada_ni_no_llego_en_cita_futura(client, negocio, dueno, fecha_futura, sql):
    id_cita = _id_cita(sql, _agendar(client, negocio, fecha_futura, "13:00")["token"])
    for estado in ("no_llego", "completada"):
        r = client.put(f"/panel/citas/{id_cita}/estado", json={"estado": estado}, headers=dueno["headers"])
        assert r.status_code == 409, r.text
    # sigue activa: la hora no se liberó y nadie más la puede tomar
    assert sql("SELECT estado FROM citas WHERE id = %s", (id_cita,), uno=True)["estado"] == "activa"
    otro = client.post(f"/publico/{negocio['slug']}/agendar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha_futura,
        "hora": "13:00", "cliente_nombre": "Otro", "cliente_telefono": "2289998877"})
    assert otro.status_code != 200


def test_marcar_no_llego_y_completada(client, negocio, dueno, fecha_futura, sql):
    id_cita = _id_cita(sql, _agendar(client, negocio, fecha_futura, "13:00")["token"])
    sql("UPDATE citas SET fecha = CURDATE() - INTERVAL 1 DAY WHERE id = %s", (id_cita,))   # ya pasó
    for estado in ("no_llego", "completada"):
        r = client.put(f"/panel/citas/{id_cita}/estado", json={"estado": estado}, headers=dueno["headers"])
        assert r.status_code == 200
    assert client.put(f"/panel/citas/{id_cita}/estado", json={"estado": "activa"},
                      headers=dueno["headers"]).status_code == 422


# ─── Recordatorios ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("entorno, origen", [
    ("development", "https://citas.ejemplo.mx"),
    ("production", "https://citas.sancodex.com"),
])
def test_recordatorios_con_enlace_de_whatsapp(client, negocio, dueno, fecha_futura, sql, monkeypatch, entorno, origen):
    monkeypatch.setenv("ENV", entorno)
    monkeypatch.setenv("URL_PUBLICA", "https://citas.ejemplo.mx/")
    token = _agendar(client, negocio, fecha_futura, "16:00")["token"]
    cancelada = _agendar(client, negocio, fecha_futura, "17:00")["token"]
    client.post(f"/cita/{cancelada}/cancelar")

    r = client.get("/panel/recordatorios", params={"fecha": fecha_futura}, headers=dueno["headers"])
    assert r.status_code == 200, r.text
    lista = r.json()
    assert len(lista) == 1  # la cancelada no sale
    url = lista[0]["whatsapp_url"]
    assert url.startswith("https://wa.me/522281112233?text=")
    texto = unquote(url.split("text=")[1])
    assert "Ana López" in texto and "16:00" in texto and "Luis" in texto
    assert texto.endswith(f"{origen}/{negocio['slug']}#t={token}")
    assert "#" not in url and cancelada not in texto

    id_cita = _id_cita(sql, token)
    nuevo = client.post(f"/panel/citas/{id_cita}/renovar-enlace", headers=dueno["headers"]).json()["token"]
    renovada = client.get("/panel/recordatorios", params={"fecha": fecha_futura}, headers=dueno["headers"]).json()
    mensaje = unquote(renovada[0]["whatsapp_url"].split("text=")[1])
    assert mensaje.endswith(f"{origen}/{negocio['slug']}#t={nuevo}")
    assert token not in mensaje

    assert client.put(f"/panel/recordatorios/{id_cita}/enviado", headers=dueno["headers"]).status_code == 200
    lista = client.get("/panel/recordatorios", params={"fecha": fecha_futura}, headers=dueno["headers"]).json()
    assert lista[0]["recordatorio_enviado"] is True


# ─── Servicios y prestadores ──────────────────────────────────────────────────
def test_crud_servicio(client, negocio, dueno):
    h = dueno["headers"]
    r = client.post("/panel/servicios", json={"nombre": "Ceja", "precio": 50, "duracion_min": 15}, headers=h)
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    r = client.put(f"/panel/servicios/{sid}", json={"nombre": "Ceja", "precio": 60, "duracion_min": 15,
                                                     "activo": False}, headers=h)
    assert r.status_code == 200
    ceja = next(s for s in client.get("/panel/servicios", headers=h).json() if s["id"] == sid)
    assert ceja["precio"] == 60 and ceja["activo"] is False

def test_mysql_impide_borrar_prestador_y_servicio_con_citas_historicas(
        client, negocio, fecha_futura, sql):
    """Las citas conservan sus referencias históricas aunque el catálogo cambie."""
    token = _agendar(client, negocio, fecha_futura, "10:00")["token"]
    cita = sql("SELECT id FROM citas WHERE token = %s", (token,), uno=True)

    with pytest.raises(IntegrityError):
        sql("DELETE FROM prestadores WHERE id = %s", (negocio["luis"],))
    with pytest.raises(IntegrityError):
        sql("DELETE FROM servicios WHERE id = %s", (negocio["corte"],))

    # Los intentos fallidos no deben borrar ni alterar la cita.
    conservada = sql(
        "SELECT prestador_id, servicio_id, estado FROM citas WHERE id = %s",
        (cita["id"],), uno=True,
    )
    assert conservada == {
        "prestador_id": negocio["luis"],
        "servicio_id": negocio["corte"],
        "estado": "activa",
    }


def test_mysql_impide_valores_invalidos_en_catalogo(negocio, sql):
    """Las reglas críticas del catálogo también se aplican fuera de la API."""
    with pytest.raises(MySQLError):
        sql(
            "INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES (%s, 'Precio inválido', -1, 30)",
            (negocio["id"],),
        )
    with pytest.raises(MySQLError):
        sql(
            "INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES (%s, 'Duración inválida', 10, 7)",
            (negocio["id"],),
        )
    with pytest.raises(MySQLError):
        sql(
            "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
            "VALUES (%s, %s, 'Extra fuera de rango', 100000, 0)",
            (negocio["id"], negocio["corte"]),
        )
    with pytest.raises(MySQLError):
        sql(
            "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
            "VALUES (%s, %s, 'Extra con duración inválida', 10, 7)",
            (negocio["id"], negocio["corte"]),
        )


@pytest.mark.parametrize("datos", [
    {"nombre": "X", "precio": -1, "duracion_min": 30},
    {"nombre": "X", "precio": 10, "duracion_min": 7},
    {"nombre": "", "precio": 10, "duracion_min": 30},
])
def test_servicio_invalido(client, dueno, datos):
    assert client.post("/panel/servicios", json=datos, headers=dueno["headers"]).status_code == 422


def test_crear_prestador_con_servicios_y_agendar(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    r = client.post("/panel/prestadores", json={"nombre": "Pepe", "servicio_ids": [negocio["combo"]]}, headers=h)
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    pepe = next(p for p in client.get("/panel/prestadores", headers=h).json() if p["id"] == pid)
    assert pepe["servicio_ids"] == [negocio["combo"]]

    assert pepe["tiene_horario"] is False
    # sin horario todavía: no tiene horas libres
    libres = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": pid, "servicio_id": negocio["combo"], "fecha": fecha_futura}).json()["horas"]
    assert libres == []
    r = client.put(f"/panel/prestadores/{pid}/horarios", headers=h, json=dict(version_esperada=[], rangos=[
        {"dia_semana": d, "hora_inicio": "10:00", "hora_fin": "14:00"} for d in range(7)]))
    assert r.status_code == 200, r.text
    libres = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": pid, "servicio_id": negocio["combo"], "fecha": fecha_futura}).json()["horas"]
    assert libres[0] == "10:00" and libres[-1] == "13:00"
    actualizado = next(p for p in client.get("/panel/prestadores", headers=h).json() if p["id"] == pid)
    assert actualizado["tiene_horario"] is True


def test_desactivar_prestador_lo_quita_de_la_pagina(client, negocio, dueno, fecha_futura):
    r = client.put(f"/panel/prestadores/{negocio['mario']}", headers=dueno["headers"],
                   json={"nombre": "Mario", "activo": False, "servicio_ids": [negocio["corte"]]})
    assert r.status_code == 200
    r = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["mario"], "servicio_id": negocio["corte"], "fecha": fecha_futura})
    assert r.status_code == 404


# ─── Horarios ─────────────────────────────────────────────────────────────────
def test_horario_partido_y_dia_de_descanso(client, negocio, dueno):
    h = dueno["headers"]
    rangos = [{"dia_semana": 0, "hora_inicio": "10:00", "hora_fin": "14:00"},
              {"dia_semana": 0, "hora_inicio": "16:00", "hora_fin": "20:00"}]
    ruta = f"/panel/prestadores/{negocio['luis']}/horarios"
    assert client.put(ruta, json=dict(rangos=rangos, version_esperada=client.get(ruta, headers=h).json()), headers=h).status_code == 200
    guardado = client.get(f"/panel/prestadores/{negocio['luis']}/horarios", headers=h).json()
    assert guardado == [{"dia_semana": 0, "hora_inicio": "10:00", "hora_fin": "14:00"},
                        {"dia_semana": 0, "hora_inicio": "16:00", "hora_fin": "20:00"}]


@pytest.mark.parametrize("rangos", [
    [{"dia_semana": 1, "hora_inicio": "14:00", "hora_fin": "10:00"}],
    [{"dia_semana": 1, "hora_inicio": "10:00", "hora_fin": "15:00"},
     {"dia_semana": 1, "hora_inicio": "14:00", "hora_fin": "18:00"}],
])
def test_horario_invalido_no_borra_el_anterior(client, negocio, dueno, rangos):
    h = dueno["headers"]
    url = f"/panel/prestadores/{negocio['luis']}/horarios"
    antes = client.get(url, headers=h).json()
    assert client.put(url, json=dict(rangos=rangos, version_esperada=antes), headers=h).status_code == 400
    assert client.get(url, headers=h).json() == antes


# ─── Bloqueos ─────────────────────────────────────────────────────────────────
def test_bloqueo_avisa_citas_en_conflicto_y_quita_horas(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    _agendar(client, negocio, fecha_futura, "19:30")
    r = client.post("/panel/bloqueos", headers=h, json={
        "prestador_id": negocio["luis"], "inicio": f"{fecha_futura}T19:00", "fin": f"{fecha_futura}T21:00",
        "motivo": "El jueves salgo a las 7"})
    assert r.status_code == 200, r.text
    assert [c["hora_inicio"] for c in r.json()["citas_en_conflicto"]] == ["19:30"]
    libres = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha_futura}).json()["horas"]
    assert "18:30" in libres and "19:00" not in libres

    bloqueos = client.get("/panel/bloqueos", headers=h).json()
    assert len(bloqueos) == 1
    assert client.delete(f"/panel/bloqueos/{bloqueos[0]['id']}", headers=h).status_code == 200
    assert client.get("/panel/bloqueos", headers=h).json() == []


# ─── Apariencia ───────────────────────────────────────────────────────────────
def test_apariencia(client, negocio, dueno):
    h = dueno["headers"]
    datos = {"nombre": "Barbería Nueva", "whatsapp": "228 555 6677", "tema": "oscuro",
             "color_principal": "#112233", "color_fondo": "#000000", "instagram": "@nueva"}
    assert client.put("/panel/apariencia", json=datos, headers=h).status_code == 200
    guardado = client.get("/panel/apariencia", headers=h).json()
    assert guardado["whatsapp"] == "522285556677"
    assert guardado["tema"] == "oscuro" and guardado["slug"] == negocio["slug"]
    malo = {**datos, "color_principal": "red; background:url(x)"}
    assert client.put("/panel/apariencia", json=malo, headers=h).status_code == 422


def test_mysql_impide_asignacion_de_servicio_de_otro_negocio(crear_negocio, sql):
    negocio_a, negocio_b = crear_negocio(), crear_negocio()

    with pytest.raises(IntegrityError):
        sql(
            "INSERT INTO prestador_servicios (negocio_id, prestador_id, servicio_id) "
            "VALUES (%s, %s, %s)",
            (negocio_a["id"], negocio_a["luis"], negocio_b["corte"])
        )


# ─── Aislamiento entre negocios ───────────────────────────────────────────────
def test_un_dueno_no_toca_otro_negocio(client, crear_negocio, crear_usuario, fecha_futura, sql):
    a, b = crear_negocio(), crear_negocio()
    dueno_a = crear_usuario(a["id"])["headers"]
    token_b = _agendar(client, b, fecha_futura, "10:00", nombre="Cliente de B")["token"]
    cita_b = _id_cita(sql, token_b)

    agenda_a = client.get("/panel/agenda", params={"fecha": fecha_futura}, headers=dueno_a).json()
    assert agenda_a == []
    assert client.get("/panel/recordatorios", params={"fecha": fecha_futura}, headers=dueno_a).json() == []

    peticiones = [
        ("put", f"/panel/citas/{cita_b}/estado", {"estado": "cancelada"}),
        ("put", f"/panel/recordatorios/{cita_b}/enviado", None),
        ("put", f"/panel/servicios/{b['corte']}", {"nombre": "Hackeado", "precio": 1, "duracion_min": 30}),
        ("put", f"/panel/prestadores/{b['luis']}", {"nombre": "Hackeado", "servicio_ids": []}),
        ("get", f"/panel/prestadores/{b['luis']}/horarios", None),
        ("put", f"/panel/prestadores/{b['luis']}/horarios", dict(rangos=[], version_esperada=[])),
        ("post", "/panel/bloqueos", {"prestador_id": b["luis"], "inicio": f"{fecha_futura}T09:00",
                                     "fin": f"{fecha_futura}T21:00"}),
    ]
    for metodo, url, cuerpo in peticiones:
        kwargs = {"headers": dueno_a}
        if cuerpo is not None:
            kwargs["json"] = cuerpo
        r = getattr(client, metodo)(url, **kwargs)
        assert r.status_code == 404, (metodo, url, r.status_code, r.text)

    # A no puede asignarse servicios de B
    r = client.post("/panel/prestadores", json={"nombre": "X", "servicio_ids": [b["corte"]]}, headers=dueno_a)
    assert r.status_code == 400

    # Bloqueo de B: A no lo ve ni lo borra
    dueno_b = crear_usuario(b["id"])["headers"]
    id_bloqueo = client.post("/panel/bloqueos", headers=dueno_b, json={
        "prestador_id": b["luis"], "inicio": f"{fecha_futura}T20:00", "fin": f"{fecha_futura}T21:00"}).json()["id"]
    assert client.get("/panel/bloqueos", headers=dueno_a).json() == []
    assert client.delete(f"/panel/bloqueos/{id_bloqueo}", headers=dueno_a).status_code == 404

    # Nada de B cambió
    fila = sql("SELECT estado, recordatorio_enviado FROM citas WHERE id = %s", (cita_b,), uno=True)
    assert (fila["estado"], fila["recordatorio_enviado"]) == ("activa", 0)
    assert sql("SELECT nombre FROM servicios WHERE id = %s", (b["corte"],), uno=True)["nombre"] == "Corte"
    assert sql("SELECT COUNT(*) AS n FROM horarios WHERE prestador_id = %s", (b["luis"],), uno=True)["n"] == 7




def test_ip_cliente_ignora_cf_connecting_ip():
    from starlette.requests import Request
    from auth import _ip_cliente
    scope = {"type": "http", "headers": [(b"cf-connecting-ip", b"1.2.3.4")], "client": ("9.9.9.9", 1234)}
    assert _ip_cliente(Request(scope)) == "9.9.9.9"





def test_cambiar_password_revierte_hash_sesion_y_push_si_falla_limpieza(
        client, negocio, dueno, sql, monkeypatch):
    import auth
    from auth import pwd_context

    password_original = "actual123"
    password_nueva = "nueva1234"
    sql(
        "UPDATE usuarios SET password_hash = %s WHERE id = %s",
        (pwd_context.hash(password_original), dueno["id_usuario"]),
    )
    antes = sql(
        "SELECT password_hash, token_version FROM usuarios WHERE id = %s",
        (dueno["id_usuario"],), uno=True,
    )
    endpoint = f"https://fcm.googleapis.com/fcm/send/rollback-password-{negocio['id']}"
    sql(
        """INSERT INTO push_suscripciones (negocio_id, usuario_id, endpoint, p256dh, auth)
           VALUES (%s, %s, %s, 'x', 'y')""",
        (negocio["id"], dueno["id_usuario"], endpoint),
    )

    conectar_real = auth.conectar_bd
    rollbacks = []

    class CursorFallaLimpieza:
        def __init__(self, cursor):
            self.cursor_real = cursor

        def execute(self, query, params=None):
            if query.strip().upper().startswith("DELETE FROM PUSH_SUSCRIPCIONES"):
                raise RuntimeError("fallo inducido al limpiar push")
            return self.cursor_real.execute(query, params or ())

        def __getattr__(self, nombre):
            return getattr(self.cursor_real, nombre)

    class ConexionFallaLimpieza:
        def __init__(self):
            self.real = conectar_real()

        def cursor(self, *args, **kwargs):
            return CursorFallaLimpieza(self.real.cursor(*args, **kwargs))

        def commit(self):
            return self.real.commit()

        def rollback(self):
            rollbacks.append(True)
            return self.real.rollback()

        def close(self):
            return self.real.close()

    with monkeypatch.context() as m:
        m.setattr(auth, "conectar_bd", ConexionFallaLimpieza)
        respuesta = client.put(
            "/yo/password",
            json={"password_actual": password_original, "password_nueva": password_nueva},
            headers=dueno["headers"],
        )

    assert respuesta.status_code == 500
    assert rollbacks
    despues = sql(
        "SELECT password_hash, token_version FROM usuarios WHERE id = %s",
        (dueno["id_usuario"],), uno=True,
    )
    assert despues == antes
    assert sql(
        "SELECT id FROM push_suscripciones WHERE endpoint = %s",
        (endpoint,), uno=True,
    ) is not None
    assert client.get("/panel/agenda", headers=dueno["headers"]).status_code == 200
    assert pwd_context.verify(password_original, despues["password_hash"])
    assert not pwd_context.verify(password_nueva, despues["password_hash"])

def test_cambiar_password_exige_minimo_8_caracteres(client, dueno):
    r = client.put("/yo/password", json={"password_actual": "cualquiera", "password_nueva": "1234567"},
                   headers=dueno["headers"])
    assert r.status_code == 422

def test_panel_crea_variante_extra_y_agenda_con_cotizacion(client, negocio, dueno, fecha_futura, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    h = dueno["headers"]
    variante = client.post(f"/panel/servicios/{negocio['corte']}/variantes", headers=h, json={
        "nombre": "Corte premium", "precio": 250, "duracion_min": 45, "activo": True})
    assert variante.status_code == 200, variante.text
    variante_id = variante.json()["id"]

    extra = client.post(f"/panel/servicios/{negocio['corte']}/extras", headers=h, json={
        "nombre": "Diseño de ceja", "precio": 40, "duracion_min": 10, "activo": True})
    assert extra.status_code == 200, extra.text
    extra_id = extra.json()["id"]

    catalogo = client.get("/panel/servicios", headers=h).json()
    assert any(s["id"] == variante_id and s["padre_id"] == negocio["corte"] for s in catalogo)
    extras = client.get("/panel/servicios/extras", headers=h).json()
    assert any(e["id"] == extra_id and e["servicio_id"] == negocio["corte"] for e in extras)

    cotizada = client.post("/panel/cotizar", headers=h, json={
        "prestador_id": negocio["luis"], "servicio_id": variante_id, "extras_ids": [extra_id]})
    assert cotizada.status_code == 200, cotizada.text
    assert cotizada.json()["precio"] == 290.0
    assert cotizada.json()["duracion_min"] == 55

    reserva = client.post("/panel/citas", headers=h, json={
        "prestador_id": negocio["luis"], "servicio_id": variante_id,
        "cotizacion_token": cotizada.json()["cotizacion_token"],
        "fecha": fecha_futura, "hora": "10:00", "cliente_nombre": "Cliente del panel"})
    assert reserva.status_code == 200, reserva.text
    cita = sql("SELECT id, precio, hora_fin FROM citas WHERE id = %s",
               (reserva.json()["id"],), uno=True)
    assert float(cita["precio"]) == 290.0
    assert str(cita["hora_fin"]) == "10:55:00"
    assert sql("SELECT nombre FROM cita_extras WHERE cita_id = %s", (cita["id"],), uno=True)["nombre"] == "Diseño de ceja"
    agenda = client.get("/panel/agenda", params={"fecha": fecha_futura}, headers=h)
    assert agenda.status_code == 200, agenda.text
    cita_panel = next(c for c in agenda.json() if c["id"] == reserva.json()["id"])
    assert [e["nombre"] for e in cita_panel["extras"]] == ["Diseño de ceja"]


def test_cotizacion_no_acepta_extra_de_otro_negocio(client, negocio, crear_negocio, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    otro = crear_negocio()
    extra_id = sql(
        "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Extra ajeno', 30, 10)",
        (otro["id"], otro["corte"]))
    r = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": [extra_id]})
    assert r.status_code == 422


def test_no_crea_variante_ni_extra_bajo_servicio_principal_inactivo(client, dueno, negocio, sql):
    headers = dueno["headers"]
    sql("UPDATE servicios SET activo = 0 WHERE id = %s", (negocio["corte"],))

    variante = client.post(f"/panel/servicios/{negocio['corte']}/variantes", headers=headers, json={
        "nombre": "Variante no permitida", "precio": 200, "duracion_min": 45, "activo": True})
    extra = client.post(f"/panel/servicios/{negocio['corte']}/extras", headers=headers, json={
        "nombre": "Extra no permitido", "precio": 25, "duracion_min": 15, "activo": True})

    assert variante.status_code == 409, variante.text
    assert extra.status_code == 409, extra.text
    assert sql("SELECT COUNT(*) AS n FROM servicios WHERE padre_id = %s",
               (negocio["corte"],), uno=True)["n"] == 0
    assert sql("SELECT COUNT(*) AS n FROM servicio_extras WHERE servicio_id = %s",
               (negocio["corte"],), uno=True)["n"] == 0


def test_apariencia_rechaza_whatsapp_de_otro_negocio(client, negocio, dueno, crear_negocio, sql):
    otro = crear_negocio()
    whatsapp_ajeno = sql("SELECT whatsapp FROM negocios WHERE id = %s", (otro["id"],), uno=True)["whatsapp"]
    antes = client.get("/panel/apariencia", headers=dueno["headers"]).json()
    datos = {k: antes[k] for k in (
        "nombre", "plantilla", "tema", "color_principal", "color_fondo",
        "mensaje_bienvenida", "instagram", "direccion"
    )}
    datos["whatsapp"] = whatsapp_ajeno

    respuesta = client.put("/panel/apariencia", json=datos, headers=dueno["headers"])
    assert respuesta.status_code == 409, respuesta.text
    despues = client.get("/panel/apariencia", headers=dueno["headers"]).json()
    assert despues["whatsapp"] == antes["whatsapp"]


def test_cambiar_password_revoca_tokens_anteriores_y_entrega_sesion_nueva(
        client, dueno, sql):
    import jwt
    from auth import SECRET_KEY, ALGORITHM, pwd_context

    actual = "clave-anterior-123"
    nueva = "clave-nueva-segura-456"
    sql("UPDATE usuarios SET password_hash = %s WHERE id = %s",
        (pwd_context.hash(actual), dueno["id_usuario"]))
    version_antes = sql(
        "SELECT token_version FROM usuarios WHERE id = %s",
        (dueno["id_usuario"],), uno=True,
    )["token_version"]
    token_anterior = dueno["headers"]["Authorization"].split()[1]

    respuesta = client.put("/yo/password", headers=dueno["headers"], json={
        "password_actual": actual, "password_nueva": nueva,
    })
    assert respuesta.status_code == 200, respuesta.text
    token_nuevo = respuesta.json()["access_token"]
    version_despues = sql(
        "SELECT token_version FROM usuarios WHERE id = %s",
        (dueno["id_usuario"],), uno=True,
    )["token_version"]
    assert version_despues == version_antes + 1

    viejo = client.get("/panel/agenda", headers={
        "Authorization": f"Bearer {token_anterior}",
    })
    nuevo = client.get("/panel/agenda", headers={
        "Authorization": f"Bearer {token_nuevo}",
    })
    assert viejo.status_code == 401
    assert nuevo.status_code == 200

    claims = jwt.decode(token_nuevo, SECRET_KEY, algorithms=[ALGORITHM])
    assert claims["rol"] == "dueno"
    assert claims["token_version"] == version_despues


@pytest.mark.parametrize("cambio", ["cancelada", "completada", "no_llego", "suspendido"])
def test_enlace_sin_datos_al_cerrar_o_suspender(client, negocio, fecha_futura, sql, cambio):
    token = _agendar(client, negocio, fecha_futura, "10:00")["token"]
    if cambio == "cancelada":
        assert client.post(f"/cita/{token}/cancelar").json() == {"estado": "cancelada"}
    elif cambio == "suspendido":
        sql("UPDATE negocios SET activo=0 WHERE id=%s", (negocio["id"],))
    else:
        sql("UPDATE citas SET estado=%s WHERE token=%s", (cambio, token))
    respuesta = client.get(f"/cita/{token}")
    assert respuesta.status_code == 404
    assert respuesta.json() == {"detail": "Cita no encontrada"}


def test_vigencia_enlace_hasta_24_horas_despues_del_fin(client, negocio, fecha_futura, monkeypatch):
    from datetime import datetime, timedelta
    from routers import publico
    token = _agendar(client, negocio, fecha_futura, "10:00")["token"]
    limite = datetime.fromisoformat(fecha_futura + "T10:30") + timedelta(days=1)
    monkeypatch.setattr(publico, "ahora_mx", lambda: limite - timedelta(seconds=1))
    assert client.get(f"/cita/{token}").status_code == 200
    monkeypatch.setattr(publico, "ahora_mx", lambda: limite)
    assert client.get(f"/cita/{token}").status_code == 404


def test_renovar_enlace_solo_dueno_de_cita_vigente(client, negocio, dueno, fecha_futura, sql,
                                                  crear_usuario, crear_negocio):
    token = _agendar(client, negocio, fecha_futura, "10:00")["token"]
    ruta = f"/panel/citas/{_id_cita(sql, token)}/renovar-enlace"
    otro = crear_usuario(crear_negocio()["id"])
    assert client.post(ruta, headers=otro["headers"]).status_code == 404
    r = client.post(ruta, headers=dueno["headers"])
    assert r.status_code == 200
    nuevo = r.json()["token"]
    assert nuevo != token and r.json()["slug"] == negocio["slug"]
    assert client.get(f"/cita/{token}").status_code == 404
    assert client.post(f"/cita/{token}/cancelar").status_code == 404
    assert client.get(f"/cita/{nuevo}").status_code == 200
    assert client.post(f"/cita/{nuevo}/cancelar").status_code == 200
    assert client.post(ruta, headers=dueno["headers"]).status_code == 409


def test_nombres_contratados_en_reserva_publica_y_manual(client, negocio, dueno, fecha_futura, sql):
    h = dueno["headers"]
    token = _agendar(client, negocio, fecha_futura, "10:00")["token"]
    manual = client.post("/panel/citas", headers=h, json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha_futura,
        "hora": "12:00", "cliente_nombre": "Otra persona", "cliente_telefono": "2281112244"})
    assert manual.status_code == 200
    sql("UPDATE servicios SET nombre='Estilo', precio=220, duracion_min=60 WHERE id=%s", (negocio["corte"],))
    sql("UPDATE prestadores SET nombre='Leo' WHERE id=%s", (negocio["luis"],))
    mover = client.post(f"/cita/{token}/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "11:00"})
    assert mover.status_code == 200
    ficha = client.get(f"/cita/{token}").json()
    agenda = client.get(f"/panel/agenda?fecha={fecha_futura}", headers=h).json()
    avisos = client.get(f"/panel/recordatorios?fecha={fecha_futura}", headers=h).json()
    assert len(agenda) == len(avisos) == 2
    for cita in [ficha, *agenda, *avisos]:
        assert (cita["servicio"], cita["prestador"], cita["precio"]) == ("Corte", "Luis", 150)
    assert agenda[0]["hora_fin"] == "11:30"

    # Una cita previa a 018 carece de evidencia del nombre original.
    sql("UPDATE citas SET servicio_nombre=NULL, prestador_nombre=NULL WHERE token=%s", (token,))
    anterior = client.get(f"/cita/{token}").json()
    assert (anterior["servicio"], anterior["prestador"]) == ("Estilo", "Leo")


@pytest.mark.parametrize("inicio,fin", [("17:00Z", "18:00Z"), ("13:00-04:00", "14:00-04:00"),
                                        ("11:00", "12:00")])
def test_bloqueos_equivalentes_en_hora_local(client, negocio, dueno, fecha_futura, inicio, fin):
    h = dueno["headers"]
    _agendar(client, negocio, fecha_futura, "11:00")
    r = client.post("/panel/bloqueos", headers=h, json={
        "prestador_id": negocio["luis"], "inicio": f"{fecha_futura}T{inicio}", "fin": f"{fecha_futura}T{fin}"})
    assert r.status_code == 200 and len(r.json()["citas_en_conflicto"]) == 1
    bloqueo, = client.get("/panel/bloqueos", headers=h).json()
    assert (bloqueo["inicio"], bloqueo["fin"]) == (fecha_futura + "T11:00", fecha_futura + "T12:00")


def test_bloqueo_con_cambio_de_dia_y_orden_real(client, negocio, dueno, fecha_futura):
    from datetime import date, timedelta
    ayer = (date.fromisoformat(fecha_futura) - timedelta(days=1)).isoformat()
    h = dueno["headers"]
    datos = {"prestador_id": negocio["luis"], "inicio": fecha_futura + "T05:00Z", "fin": fecha_futura + "T06:30Z"}
    assert client.post("/panel/bloqueos", json=datos, headers=h).status_code == 200
    bloqueo, = client.get("/panel/bloqueos", headers=h).json()
    assert (bloqueo["inicio"], bloqueo["fin"]) == (ayer + "T23:00", fecha_futura + "T00:30")
    datos.update(inicio=fecha_futura + "T12:00-06:00", fin=fecha_futura + "T17:00Z")
    assert client.post("/panel/bloqueos", json=datos, headers=h).status_code == 400


def test_pendientes_acota_fecha_y_respeta_hora_exacta(negocio, fecha_futura, client, monkeypatch, sql):
    from datetime import datetime, timedelta
    from unittest.mock import Mock
    from routers import panel

    ahora = datetime.fromisoformat(fecha_futura + "T11:00")
    siguiente = (ahora.date() + timedelta(days=1)).isoformat()
    for i, (dia, hora) in enumerate([(fecha_futura, "10:30"), (fecha_futura, "11:00"),
                                     (fecha_futura, "11:30"), (siguiente, "09:00")]):
        r = client.post(f"/publico/{negocio['slug']}/agendar", json={
            "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": dia,
            "hora": hora, "cliente_nombre": "Ana", "cliente_telefono": f"228555112{i}"})
        assert r.status_code == 200
    reloj = Mock(return_value=ahora)
    monkeypatch.setattr(panel, "ahora_mx", reloj)
    cursor = Mock()
    panel._citas_pendientes(cursor, negocio["id"], negocio["luis"])
    consulta, parametros = cursor.execute.call_args.args
    reloj.assert_called_once_with()
    assert "c.fecha >= %s" in consulta and parametros[-2:] == (ahora.date(), ahora)
    assert [(fila["fecha"], fila["hora_inicio"]) for fila in sql(consulta, parametros)] == [
        (ahora.date(), timedelta(hours=11, minutes=30)),
        (ahora.date() + timedelta(days=1), timedelta(hours=9)),
    ]


def test_a02_vencimiento_conserva_lectura_y_cancelacion(client, negocio, dueno, fecha_futura, sql):
    from datetime import timedelta
    from disponibilidad import ahora_mx

    hoy = ahora_mx().date()
    h = dueno["headers"]
    def vence(dias):
        sql("UPDATE negocios SET vence_el=%s WHERE id=%s", (hoy + timedelta(days=dias), negocio["id"]))

    vence(1)
    primera = _agendar(client, negocio, fecha_futura, "10:00")["token"]
    vence(0)  # El último día sigue siendo válido en México.
    segunda = _agendar(client, negocio, fecha_futura, "11:00")["token"]
    id_cita = _id_cita(sql, segunda)
    ruta = f"/panel/citas/{id_cita}"
    datos = dict(prestador_id=negocio["luis"], servicio_id=negocio["corte"], fecha=fecha_futura,
                 hora="12:00", cliente_nombre="Prueba", cliente_telefono="2280000000")
    assert client.get(f"/cita/{primera}").status_code == 200
    vence(-1)
    agenda = client.get(f"/panel/agenda?fecha={fecha_futura}", headers=h)
    assert agenda.status_code == 200 and len(agenda.json()) == 2
    assert client.get("/yo", headers=h).json()["plan_vencido"] is True
    assert client.get(f"/cita/{primera}").json()["permite_reprogramar"] is False
    assert client.post("/panel/citas", json=datos, headers=h).status_code == 402
    assert client.post(f"/publico/{negocio['slug']}/agendar", json=datos).status_code == 404
    mover = dict(fecha=fecha_futura, hora="12:00")
    assert client.put(ruta + "/reprogramar", json=mover, headers=h).status_code == 402
    assert client.post(f"/cita/{primera}/reprogramar", json=mover).status_code == 404
    assert client.put(ruta + "/estado", json={"estado": "completada"}, headers=h).status_code == 402
    assert client.post(f"/cita/{primera}/cancelar").status_code == 200
    assert client.put(ruta + "/estado", json={"estado": "cancelada"}, headers=h).status_code == 200
    assert client.get(f"/cita/{segunda}").status_code == 404
    vence(5)
    assert client.post("/panel/citas", json=datos, headers=h).status_code == 200
    assert client.get(f"/publico/{negocio['slug']}").status_code == 200
