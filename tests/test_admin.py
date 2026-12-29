"""Tests del superadmin (Fase 5): permisos, alta, activar, vencimiento y contraseña."""
import itertools
import pytest

_n = itertools.count(1)


@pytest.fixture
def admin(client, crear_usuario):
    return crear_usuario(None, "admin")["headers"]


def _alta(**cambios):
    i = next(_n)
    datos = {"zona_horaria": "America/Mexico_City", "nombre": f"Uñas Lola {i}", "slug": f"lola-{i}", "tipo": "unas", "whatsapp": f"228123{i:04d}",
             "email": f"Lola{i}@Test.local", "vence_el": None}
    datos.update(cambios)
    datos.setdefault("repetir_whatsapp", datos["whatsapp"])
    return datos


def _crear(client, admin, **cambios):
    datos = _alta(**cambios)
    r = client.post("/admin/negocios", json=datos, headers=admin)
    assert r.status_code == 200, r.text
    activacion = client.post("/auth/activar", json=_activacion(r.json()["invitacion"]))
    assert activacion.status_code == 200
    return {**datos, "id": r.json()["id"]}


def _login(client, n, password="secreta123"):
    return client.post("/login", json={"email": n["email"], "password": password})


def _sesion(client, n):
    return {"Authorization": f"Bearer {_login(client, n).json()['access_token']}"}


def test_un_dueno_no_entra_al_superadmin(client, dueno):
    h = dueno["headers"]
    assert client.get("/admin/negocios").status_code == 401
    assert client.get("/admin/negocios", headers=h).status_code == 403
    assert client.post("/admin/negocios", json=_alta(), headers=h).status_code == 403
    for ruta, cuerpo in (("activo", {"activo": False}), ("vence", {"vence_el": None})):
        assert client.put(f"/admin/negocios/1/{ruta}", json=cuerpo, headers=h).status_code == 403


def test_alta_crea_negocio_y_dueno(client, admin):
    n = _crear(client, admin)
    assert client.get("/yo", headers=_sesion(client, n)).json()["slug"] == n["slug"]
    assert client.get(f"/publico/{n['slug']}").status_code == 404  # El dueño aún no publicó.
    fila = next(x for x in client.get("/admin/negocios", headers=admin, params={"buscar": n["slug"]}).json()["negocios"] if x["id"] == n["id"])
    assert fila["email"] == n["email"].lower() and fila["whatsapp"] == "52" + n["whatsapp"]
    assert fila["activo"] is True and fila["vencido"] is False


def test_alta_repetida_no_deja_nada_a_medias(client, admin, sql):
    n = _crear(client, admin)
    assert client.post("/admin/negocios", json=_alta(slug=n["slug"]), headers=admin).status_code == 409
    nuevo = _alta(email=n["email"].upper())
    assert client.post("/admin/negocios", json=nuevo, headers=admin).status_code == 409
    assert sql("SELECT id FROM negocios WHERE slug = %s", (nuevo["slug"],), uno=True) is None


def test_alta_repetida_no_permite_whatsapp(client, admin):
    n = _crear(client, admin)
    respuesta = client.post("/admin/negocios", json=_alta(whatsapp=n["whatsapp"]), headers=admin)
    assert respuesta.status_code == 409, respuesta.text


@pytest.mark.parametrize("cambios", [{"slug": "negocio"}, {"slug": "admin"}, {"slug": "el filo"},
                                     {"slug": "uñas"}, {"email": "sin-arroba"}, {"password": "123"},
                                     {"password": "1234567"}])
def test_alta_con_datos_invalidos(client, admin, cambios):
    assert client.post("/admin/negocios", json=_alta(**cambios), headers=admin).status_code == 422


def test_desactivar_cierra_panel_y_pagina_publica(client, admin):
    n = _crear(client, admin)
    h = _sesion(client, n)
    assert client.get("/panel/agenda", headers=h).status_code == 200   # queda en caché
    url = f"/admin/negocios/{n['id']}/activo"
    assert client.put(url, json={"activo": False}, headers=admin).status_code == 200
    assert client.get("/panel/agenda", headers=h).status_code == 401
    assert client.get(f"/publico/{n['slug']}").status_code == 404
    assert client.put(url, json={"activo": True}, headers=admin).status_code == 200
    assert client.get("/panel/agenda", headers=h).status_code == 200


def test_vencimiento(client, admin, sql):
    n = _crear(client, admin)
    h = _sesion(client, n)
    assert client.get("/panel/agenda", headers=h).status_code == 200
    url = f"/admin/negocios/{n['id']}/vence"
    assert client.put(url, json={"vence_el": "2020-01-01"}, headers=admin).status_code == 409
    assert client.put(url, json={"vence_el": None}, headers=admin).status_code == 422
    sql("UPDATE negocios SET vence_el='2020-01-01' WHERE id=%s", (n["id"],))
    assert client.get("/panel/agenda", headers=h).status_code == 200
    assert client.get("/panel/servicios", headers=h).status_code == 402
    assert client.get(f"/publico/{n['slug']}").status_code == 404
    assert client.put(url, json={"vence_el": "2099-01-31"}, headers=admin).status_code == 200
    assert sql("SELECT plan FROM negocios WHERE id = %s", (n["id"],), uno=True)["plan"] == "cortesia"
    assert client.get("/panel/servicios", headers=h).status_code == 200


def _recuperar(client, n, monkeypatch):
    from test_bloque4 import correo_falso
    enviados = correo_falso(monkeypatch)
    assert client.post("/auth/recuperar", json={"email": n["email"]}).status_code == 202
    return dict(token=enviados[0]["text"].split("#token=")[1].split()[0], password="nueva456")


def test_restablecer_password_cierra_sesiones(client, admin, monkeypatch):
    n = _crear(client, admin)
    h = _sesion(client, n)
    assert client.get("/panel/agenda", headers=h).status_code == 200
    r = client.post("/auth/restablecer", json=_recuperar(client, n, monkeypatch))
    assert r.status_code == 200, r.text
    assert client.get("/panel/agenda", headers=h).status_code == 401
    assert _login(client, n).status_code == 401
    assert _login(client, n, "nueva456").status_code == 200




def test_restablecer_password_borra_los_avisos_del_dueno(client, admin, sql, monkeypatch):
    n = _crear(client, admin)
    endpoint = "https://fcm.googleapis.com/fcm/send/prueba-admin-reset-1"
    sql("""INSERT INTO push_suscripciones (negocio_id, usuario_id, endpoint, p256dh, auth)
           SELECT negocio_id, id, %s, 'x', 'y' FROM usuarios WHERE negocio_id = %s AND rol = 'dueno'""",
        (endpoint, n["id"]))
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (endpoint,))
    r = client.post("/auth/restablecer", json=_recuperar(client, n, monkeypatch))
    assert r.status_code == 200, r.text
    assert sql("SELECT id FROM push_suscripciones WHERE endpoint = %s", (endpoint,)) == []



def test_restablecer_password_revierte_hash_sesion_y_push_si_falla_limpieza(
        client, admin, sql, monkeypatch):
    from routers import recuperacion as admin_router

    n = _crear(client, admin)
    datos = _recuperar(client, n, monkeypatch)
    sesion = _sesion(client, n)
    dueno = sql(
        "SELECT id, password_hash, token_version FROM usuarios WHERE negocio_id = %s AND rol = 'dueno'",
        (n["id"],), uno=True,
    )
    endpoint = f"https://fcm.googleapis.com/fcm/send/rollback-reset-{n['id']}"
    sql(
        """INSERT INTO push_suscripciones (negocio_id, usuario_id, endpoint, p256dh, auth)
           VALUES (%s, %s, %s, 'x', 'y')""",
        (n["id"], dueno["id"], endpoint),
    )

    conectar_real = admin_router.conectar_bd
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
        m.setattr(admin_router, "conectar_bd", ConexionFallaLimpieza)
        respuesta = client.post("/auth/restablecer", json=datos)

    assert respuesta.status_code == 500
    assert rollbacks
    actual = sql(
        "SELECT password_hash, token_version FROM usuarios WHERE id = %s",
        (dueno["id"],), uno=True,
    )
    assert actual["password_hash"] == dueno["password_hash"]
    assert actual["token_version"] == dueno["token_version"]
    assert sql(
        "SELECT id FROM push_suscripciones WHERE endpoint = %s",
        (endpoint,), uno=True,
    ) is not None
    assert client.get("/panel/agenda", headers=sesion).status_code == 200
    assert _login(client, n).status_code == 200
    assert _login(client, n, "nueva456").status_code == 401


def test_negocio_inexistente(client, admin):
    assert client.put("/admin/negocios/999999/activo", json={"activo": True}, headers=admin).status_code == 404

def test_admin_captura_servicios_y_prestadores(client, admin):
    n = _crear(client, admin)
    base = f"/admin/negocios/{n['id']}"
    servicio = {"nombre": "Gelish", "precio": 200, "duracion_min": 60}
    r = client.post(f"{base}/servicios", json=servicio, headers=admin)
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    r = client.post(f"{base}/prestadores", json={"nombre": "Lola", "servicio_ids": [sid]}, headers=admin)
    assert r.status_code == 200, r.text
    pid = r.json()["id"]

    assert client.put(f"{base}/servicios/{sid}", json={**servicio, "precio": 250}, headers=admin).status_code == 200
    assert client.put(f"{base}/prestadores/{pid}", json={"nombre": "Lola G", "servicio_ids": [sid]},
                      headers=admin).status_code == 200

    # el dueño ve lo mismo en su panel
    h = _sesion(client, n)
    assert client.get("/panel/servicios", headers=h).json()[0]["precio"] == 250
    assert client.get("/panel/prestadores", headers=h).json()[0]["nombre"] == "Lola G"
    assert client.get(f"{base}/catalogo", headers=admin).json()["prestadores"][0]["servicio_ids"] == [sid]


def test_catalogo_no_mezcla_negocios(client, admin):
    a, b = _crear(client, admin), _crear(client, admin)
    servicio = {"nombre": "Corte", "precio": 100, "duracion_min": 30}
    sid = client.post(f"/admin/negocios/{a['id']}/servicios", json=servicio, headers=admin).json()["id"]
    base_b = f"/admin/negocios/{b['id']}"
    assert client.put(f"{base_b}/servicios/{sid}", json=servicio, headers=admin).status_code == 404
    assert client.post(f"{base_b}/prestadores", json={"nombre": "X", "servicio_ids": [sid]},
                       headers=admin).status_code == 400


def test_catalogo_solo_para_admin(client, admin, dueno):
    assert client.get("/admin/negocios/1/catalogo", headers=dueno["headers"]).status_code == 403
    assert client.get("/admin/negocios/999999/catalogo", headers=admin).status_code == 404

def test_admin_captura_horarios(client, admin):
    n = _crear(client, admin)
    base = f"/admin/negocios/{n['id']}/prestadores"
    pid = client.post(base, json={"nombre": "Lola"}, headers=admin).json()["id"]
    url = f"{base}/{pid}/horarios"
    turnos = [{"dia_semana": 0, "hora_inicio": "10:00", "hora_fin": "14:00"},
              {"dia_semana": 0, "hora_inicio": "16:00", "hora_fin": "20:00"}]
    assert client.put(url, json=dict(rangos=turnos, version_esperada=[]), headers=admin).status_code == 200
    assert client.get(url, headers=admin).json() == turnos
    assert client.get(f"/panel/prestadores/{pid}/horarios", headers=_sesion(client, n)).json() == turnos

    encimados = [turnos[0], {"dia_semana": 0, "hora_inicio": "13:00", "hora_fin": "15:00"}]
    assert client.put(url, json=dict(rangos=encimados, version_esperada=turnos), headers=admin).status_code == 400
    otro = _crear(client, admin)
    ajeno = f"/admin/negocios/{otro['id']}/prestadores/{pid}/horarios"
    assert client.put(ajeno, json=dict(rangos=[], version_esperada=[]), headers=admin).status_code == 404
    assert client.get(url, headers=admin).json() == turnos

def test_esquema_impone_whatsapp_unico_en_mysql(sql):
    indices = sql("""
        SELECT NON_UNIQUE, COLUMN_NAME
        FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = 'negocios'
          AND index_name = 'uq_negocios_whatsapp'
    """)
    assert indices == [{"NON_UNIQUE": 0, "COLUMN_NAME": "whatsapp"}]



def test_dueno_no_accede_a_ninguna_consulta_del_superadmin(client, admin):
    """Todas las rutas GET del router admin deben rechazar a un dueño autenticado."""
    n = _crear(client, admin)
    headers_dueno = _sesion(client, n)
    rutas = [
        "/admin/negocios",
        f"/admin/negocios/{n['id']}/catalogo",
        f"/admin/negocios/{n['id']}/prestadores/{n['id']}/horarios",
    ]

    for ruta in rutas:
        respuesta = client.get(ruta, headers=headers_dueno)
        assert respuesta.status_code == 403, f"{ruta}: {respuesta.status_code} {respuesta.text}"


@pytest.mark.parametrize("horarios", [True, False])
def test_admin_recibe_solo_cantidad_de_conflictos(client, admin, negocio, dueno, fecha_futura, horarios):
    persona = negocio["luis"]
    for hora in ("10:00", "11:00"):
        cita = {"prestador_id": persona, "servicio_id": negocio["corte"], "fecha": fecha_futura,
                "hora": hora, "cliente_nombre": "Ana", "cliente_telefono": "2281112233"}
        assert client.post("/panel/citas", json=cita, headers=dueno["headers"]).status_code == 200
    ruta = f"/prestadores/{persona}"
    if horarios:
        ruta += "/horarios"
        cambios = [{"dia_semana": d, "hora_inicio": "12:00", "hora_fin": "20:00"} for d in range(7)]
        cambios = dict(rangos=cambios, version_esperada=client.get("/panel" + ruta, headers=dueno["headers"]).json())
    else:
        cambios = {"nombre": "Luis", "activo": False, "servicio_ids": [negocio["corte"]]}
    respuesta = client.put(f"/admin/negocios/{negocio['id']}{ruta}", json=cambios, headers=admin)
    assert respuesta.status_code == 200
    assert set(respuesta.json()) == {"mensaje", "cantidad_conflictos"}
    assert respuesta.json()["cantidad_conflictos"] == 2

    if horarios:
        cambios["version_esperada"] = cambios["rangos"]
    detalle = client.put("/panel" + ruta, json=cambios, headers=dueno["headers"]).json()["citas_en_conflicto"]
    assert len(detalle) == 2
    assert all(c["cliente_nombre"] == "Ana" and c["cliente_telefono"] == "2281112233" and c["token"]
               for c in detalle)


def _activacion(invitacion):
    return {"invitacion": invitacion, "password": "secreta123", "acepta_privacidad": True, "confirma_condiciones": True, "condiciones_version": "2026-12-29-borrador",
            "aviso_version": "2026-12-29-borrador"}


def test_invitacion_caduca_y_solo_se_activa_una_vez(client, admin, sql):
    from concurrent.futures import ThreadPoolExecutor
    datos = _alta()
    assert client.post("/admin/negocios", json=dict(datos, password="clave-manual"), headers=admin).status_code == 422
    alta = client.post("/admin/negocios", json=datos, headers=admin)
    assert alta.status_code == 200
    assert set(alta.json()) == {"id", "slug", "invitacion"}
    negocio = alta.json()["id"]
    token = alta.json()["invitacion"]
    fila = sql("SELECT invitacion_hash, TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), invitacion_vence_utc) AS plazo "
               "FROM usuarios WHERE negocio_id=%s", (negocio,), uno=True)
    assert 86390 <= fila["plazo"] <= 86400 and fila["invitacion_hash"] != token.encode()
    assert _login(client, datos).status_code == 401
    url = f"/admin/negocios/{negocio}/invitacion"
    assert client.put(f"/admin/negocios/{negocio}/password", headers=admin,
                      json={"password": "clave-manual"}).status_code == 404
    renovada = client.post(url, headers=admin).json()["invitacion"]
    assert client.post("/auth/activar", json=_activacion(token)).status_code == 410
    sql("UPDATE usuarios SET invitacion_vence_utc=UTC_TIMESTAMP() WHERE negocio_id=%s", (negocio,))
    assert client.post("/auth/activar", json=_activacion(renovada)).status_code == 410
    cuerpo = _activacion(client.post(url, headers=admin).json()["invitacion"])
    assert client.post("/auth/activar", json=dict(cuerpo, confirma_condiciones=False)).status_code == 400
    assert client.post("/auth/activar", json=dict(cuerpo, acepta_privacidad=False)).status_code == 400
    with ThreadPoolExecutor(max_workers=2) as pool:
        estados = list(pool.map(lambda _: client.post("/auth/activar", json=cuerpo).status_code, range(2)))
    assert sorted(estados) == [200, 410]
    assert client.post(url, headers=admin).status_code == 409
    assert _login(client, datos).status_code == 200
    fila = sql("SELECT invitacion_hash, aviso_version, aviso_aceptado_utc FROM usuarios WHERE negocio_id=%s",
               (negocio,), uno=True)
    evidencia = sql("SELECT accion, origen FROM condiciones_usuario c JOIN usuarios u ON u.id=c.usuario_id WHERE u.negocio_id=%s", (negocio,))
    assert evidencia == [{"accion": "lectura", "origen": "invitacion"}]
    assert fila["invitacion_hash"] is None and fila["aviso_version"] == "2026-12-29-borrador" and fila["aviso_aceptado_utc"]
