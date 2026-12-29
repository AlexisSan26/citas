from datetime import timedelta

import pytest

from disponibilidad import ahora_mx


@pytest.fixture
def superadmin(client, crear_usuario):
    return crear_usuario(None, "admin")["headers"]


def test_a03_catalogo_de_ejemplo_requiere_confirmacion(client, monkeypatch, sql, negocio):
    from test_registro import _registrar
    token = _registrar(client, monkeypatch, email="revision@gmail.com", slug="borrador", whatsapp="2281117788").json()["access_token"]
    h = {"Authorization": "Bearer " + token}
    assert client.get(f"/publico/{negocio['slug']}").status_code == 200
    assert not client.get("/yo", headers=h).json()["publicado"]
    assert client.get("/publico/borrador").status_code == 404
    revision = dict(zona_horaria="America/Mexico_City", precios=True, equipo=True, horarios=True, contacto=True)
    for clave in revision:
        assert client.put("/panel/publicar", headers=h, json={**revision, clave: False}).status_code == 422
    assert client.get("/publico/borrador").status_code == 404
    assert client.put("/panel/publicar", headers=h, json=revision).status_code == 200
    assert client.get("/publico/borrador").status_code == 200
    assert sql("SELECT publicado_el FROM negocios WHERE slug='borrador'", uno=True)["publicado_el"] == ahora_mx().date()


def _cobro(client, h, negocio_id, referencia, nivel="barberia", meses=1, **opciones):
    datos = dict(nivel=nivel, meses=meses, **opciones)
    r = client.post(f"/admin/negocios/{negocio_id}/cotizar-cobro", headers=h, json=datos)
    assert r.status_code == 200, r.text
    return dict(**datos, **r.json(), referencia=referencia, confirmado=True, metodo="transferencia", folio_aceptacion="OK-1")


def test_a05_cobro_conciliado_y_referencia_unica(client, superadmin, negocio, sql, dueno):
    from suscripciones import sumar_meses
    futuro = ahora_mx().date() + timedelta(days=12)
    id_n = negocio["id"]
    sql("UPDATE negocios SET vence_el=%s WHERE id=%s", (futuro, id_n))
    ruta = f"/admin/negocios/{id_n}/cobros"
    datos = _cobro(client, superadmin, id_n, "  externo-7001  ", meses=3)
    assert datos["desde"] == (futuro + timedelta(days=1)).isoformat()
    assert datos["hasta"] == sumar_meses(futuro, 3).isoformat()
    assert datos["importe"] == 1137
    assert client.post(ruta, headers=dueno["headers"], json=datos).status_code == 403
    for cambio in [dict(confirmado=False), dict(importe=1), dict(referencia="  ")]:
        assert client.post(ruta, headers=superadmin, json={**datos, **cambio}).status_code in (409, 422)
    assert client.post(ruta, headers=superadmin, json=datos).status_code == 200
    assert client.post(ruta, headers=superadmin, json=datos).status_code == 409
    recibos = client.get(ruta, headers=superadmin).json()
    assert len(recibos) == 1 and recibos[0]["referencia"] == "EXTERNO-7001"
    assert recibos[0]["operador_id"] and recibos[0]["recibo"]
    assert sql("SELECT vence_el FROM negocios WHERE id=%s", (id_n,), uno=True)["vence_el"] == sumar_meses(futuro, 3)
    assert client.get(ruta, headers=dueno["headers"]).status_code == 403


def test_a04_ultimo_lugar_compartido_y_cambios(client, superadmin, negocio, sql, dueno):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    n = negocio["id"]
    base = f"/admin/negocios/{n}"
    def pagar(nivel):
        datos = _cobro(client, superadmin, n, "cambio-" + nivel, nivel)
        assert client.post(base + "/cobros", headers=superadmin, json=datos).status_code == 200
        return datos

    pago = pagar("equipo")
    barrera = Barrier(2)
    def crear(ruta, h):
        barrera.wait()
        return client.post(ruta + "/prestadores", headers=h, json={"nombre": "Prueba"}).status_code
    with ThreadPoolExecutor(2) as pool:
        uno = pool.submit(crear, base, superadmin)
        dos = pool.submit(crear, "/panel", dueno["headers"])
        assert sorted([uno.result(), dos.result()]) == [200, 409]
    assert client.post(base + "/cotizar-cobro", headers=superadmin, json=dict(nivel="solo", meses=1)).status_code == 409
    sql("UPDATE prestadores SET activo=0 WHERE negocio_id=%s AND id<>%s", (n, negocio["luis"]))
    baja = pagar("solo")
    assert baja["aplica_el"] == baja["desde"] > pago["hasta"]
    for ruta, h in [(base, superadmin), ("/panel", dueno["headers"])]:
        assert client.put(ruta + "/prestadores/" + str(negocio["mario"]), headers=h,
                          json={"nombre": "Mario", "activo": True}).status_code == 409
    assert pagar("barberia")["aplica_el"] == ahora_mx().date().isoformat()
    assert client.post(base + "/prestadores", headers=superadmin, json={"nombre": "Otro"}).status_code == 200


def test_a04_fundador_no_se_recicla(client, superadmin, crear_negocio, sql):
    ids = [crear_negocio()["id"] for _ in range(11)]
    hoy = ahora_mx().date()
    def pagar(n, referencia, nivel="solo", **opciones):
        datos = _cobro(client, superadmin, n, referencia, nivel, **opciones)
        r = client.post(f"/admin/negocios/{n}/cobros", headers=superadmin, json=datos)
        assert r.status_code == 200, r.text
        return datos["importe"]
    try:
        for i, n in enumerate(ids):
            sql("UPDATE prestadores SET activo=0 WHERE negocio_id=%s", (n,))
            if i < 10:
                assert pagar(n, f"fundador-{i}", fundador=True) == 169
        assert client.get("/comercial/oferta").json() == {"fundador_disponible": False}
        assert pagar(ids[0], "anualidades", meses=12) == 11*169 + 199
        for i, dias in [(1, 15), (2, 16)]:
            sql("UPDATE negocios SET vence_el=%s WHERE id=%s", (hoy - timedelta(days=dias), ids[i]))
            assert pagar(ids[i], f"tarde-{dias}") == (169 if dias == 15 else 199)
        assert pagar(ids[3], "subir", "equipo") == 279
        assert pagar(ids[3], "volver") == 199
        assert client.post(f"/admin/negocios/{ids[-1]}/cotizar-cobro", headers=superadmin,
                           json=dict(nivel="solo", meses=1, fundador=True)).status_code == 409
    finally:
        for n in ids:
            sql("DELETE FROM fundadores WHERE negocio_id=%s", (n,))


def test_m16_quince_fechas_y_avisos(client, monkeypatch, superadmin, sql):
    from test_admin import _alta, _activacion, _sesion
    from test_registro import _registrar
    hoy = ahora_mx().date()
    google = _registrar(client, monkeypatch, email="periodo@gmail.com", slug="periodo", whatsapp="2281117799")
    h = {"Authorization": "Bearer " + google.json()["access_token"]}
    datos = _alta()
    alta = client.post("/admin/negocios", json=datos, headers=superadmin).json()
    n = alta["id"]
    assert sql("SELECT vence_el FROM negocios WHERE id=%s", (n,), uno=True)["vence_el"] is None
    assert client.post("/auth/activar", json=_activacion(alta["invitacion"])).status_code == 200
    manual = _sesion(client, datos)
    for headers in [h, manual]:
        plan = client.get("/yo", headers=headers).json()["suscripcion"]
        assert plan["vence_el"] == (hoy + timedelta(days=14)).isoformat()
        assert (plan["nivel"], plan["cupo"], plan["mensualidad"]) == ("Negocio", 5, 379)
    for dias in [8, 7, 6, 3, 2, 1, 0, -1]:
        sql("UPDATE negocios SET vence_el=%s WHERE id=%s", (hoy + timedelta(days=dias), n))
        yo = client.get("/yo", headers=manual).json()
        assert yo["suscripcion"]["avisar"] == (dias in [7, 3, 1, 0, -1])
        assert yo["plan_vencido"] == (dias < 0)


def test_m17_metricas_minimas(client, negocio, sql, fecha_futura):
    from test_bloque5 import reserva
    assert client.get("/comercial/oferta").json() == {"fundador_disponible": True}
    assert client.post("/comercial/clic/otro").status_code == 422
    for accion in ["probar", "probar", "demo"]:
        assert client.post("/comercial/clic/" + accion).status_code == 204
    assert sql("SELECT * FROM clics_portada ORDER BY total") == [
        {"accion": "demo", "total": 1}, {"accion": "probar", "total": 2}]
    url = "/publico/" + negocio["slug"] + "/agendar"
    consulta = "SELECT * FROM primeras_reservas WHERE negocio_id=%s"
    assert client.post(url, json={}).status_code == 422
    assert not sql(consulta, (negocio["id"],))
    assert client.post(url, json=reserva(negocio, fecha_futura)).status_code == 200
    assert sql(consulta, (negocio["id"],)) == [{"negocio_id": negocio["id"], "fecha": ahora_mx().date()}]
    sql("UPDATE primeras_reservas SET fecha='2025-12-01' WHERE negocio_id=%s", (negocio["id"],))
    assert client.post(url, json=reserva(negocio, fecha_futura, "11:00")).status_code == 200
    assert str(sql(consulta, (negocio["id"],), uno=True)["fecha"]) == "2025-12-01"


def test_b01_directorio_y_renovacion_entre_500(client, superadmin, sql):
    hoy = ahora_mx().date()
    ayer = hoy - timedelta(days=1)
    filas = [(f"Directorio {i:03}", f"directorio-{i:03}", ayer) for i in range(500)]
    sql("INSERT INTO negocios (nombre,slug,vence_el) VALUES " + ",".join(["(%s,%s,%s)"] * 500),
        tuple(valor for fila in filas for valor in fila))
    def buscar(**params):
        return client.get("/admin/negocios", headers=superadmin, params=params).json()
    filtros = dict(buscar="directorio-", estado="vencido", hasta=ayer.isoformat())
    pagina = buscar(**filtros, pagina=25)
    assert pagina["total"] == 500 and len(pagina["negocios"]) == 20
    n = pagina["negocios"][-1]
    assert n["slug"] == "directorio-499" and n["alta"]
    assert not {"cliente_nombre", "cliente_telefono", "token"}.intersection(n)
    pago = _cobro(client, superadmin, n["id"], "ref-directorio", nivel="solo", meses=2)
    assert client.post(f"/admin/negocios/{n['id']}/cobros", headers=superadmin, json=pago).status_code == 200
    assert buscar(**filtros)["total"] == 499
    actualizado, = buscar(buscar=n["slug"], estado="pagado")["negocios"]
    assert actualizado["primer_pago"] == hoy.isoformat()
    assert actualizado["nivel"] == "solo" and actualizado["vence_el"] == pago["hasta"]
    assert actualizado["cupo"] == 1 and actualizado["citas"] == 0


def test_a07_evidencia_y_tarifas(client, superadmin, negocio):
    from suscripciones import PRECIOS, NOMBRES, OFERTA
    assert PRECIOS == {"solo": 199, "equipo": 279, "barberia": 379}
    assert NOMBRES["barberia"] == "Negocio"
    n = negocio["id"]
    ruta = f"/admin/negocios/{n}/cobros"
    datos = _cobro(client, superadmin, n, "manual-b9", meses=2)
    assert datos["importe"] == 758 and datos["oferta_version"] == OFERTA
    for cambio in [dict(metodo="otro"), dict(oferta_version="anterior"), dict(folio_aceptacion=" ")]:
        assert client.post(ruta, headers=superadmin, json={**datos, **cambio}).status_code in (409, 422)
    r = client.post(ruta, headers=superadmin, json=datos)
    assert "No es CFDI" in r.json()["leyenda"]
    recibo, = client.get(ruta, headers=superadmin).json()
    assert recibo["oferta_version"] == OFERTA and recibo["metodo"] == "transferencia"
    assert recibo["verificado_utc"] and recibo["folio_aceptacion"] == "OK-1"
    assert "No es CFDI" in recibo["leyenda"]


def test_a07_lectura_y_nueva_version_antes_del_cobro(client, monkeypatch, sql, superadmin):
    from test_registro import _registrar
    import suscripciones
    assert _registrar(client, monkeypatch, confirma_condiciones=False).status_code == 400
    assert _registrar(client, monkeypatch, condiciones_version="vieja").status_code == 409
    r = _registrar(client, monkeypatch, email="condiciones@gmail.com", slug="condiciones-prueba", whatsapp="2281117993")
    r.raise_for_status()
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    u = sql("SELECT id, negocio_id FROM usuarios WHERE email='condiciones@gmail.com'", uno=True)
    consulta = "SELECT version, accion, origen, fecha_utc FROM condiciones_usuario WHERE usuario_id=%s ORDER BY version"
    anterior = sql(consulta, (u["id"],))
    assert len(anterior) == 1 and anterior[0]["accion"] == "lectura" and anterior[0]["fecha_utc"]
    monkeypatch.setattr(suscripciones, "CONDICIONES", "prueba-aprobada")
    def pendiente():
        return client.get("/yo", headers=h).json()["suscripcion"]["condiciones_pendientes"]
    assert pendiente() == "prueba-aprobada"
    url = f"/admin/negocios/{u['negocio_id']}/cobros"
    pago = _cobro(client, superadmin, u["negocio_id"], "nuevo-acuerdo")
    assert client.post(url, headers=superadmin, json=pago).status_code == 409
    datos = {"condiciones_version": "prueba-aprobada", "confirma_condiciones": True}
    assert client.post("/yo/condiciones", headers=h, json=dict(datos, condiciones_version="vieja")).status_code == 409
    for _ in range(2):
        client.post("/yo/condiciones", headers=h, json=datos).raise_for_status()
    assert not pendiente()
    historial = sql(consulta, (u["id"],))
    assert len(historial) == 2 and historial[0] == anterior[0]
    assert historial[1]["accion"] == "aceptacion" and historial[1]["origen"] == "panel"
    client.post(url, headers=superadmin, json=pago).raise_for_status()
