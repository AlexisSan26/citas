"""
Tests de la Fase 2: horas libres, agendar, cancelar y reprogramar por token,
aislamiento entre negocios y reservas simultáneas (solo una gana).
"""
import threading
from datetime import date, timedelta
import pytest
import mysql.connector


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _libres(client, n, fecha, prestador=None, servicio=None):
    r = client.get(f"/publico/{n['slug']}/horas_libres", params={
        "prestador_id": prestador or n["luis"], "servicio_id": servicio or n["corte"], "fecha": fecha,
    })
    assert r.status_code == 200, r.text
    return r.json()["horas"]


def _agendar(client, n, fecha, hora, prestador=None, servicio=None, nombre="Cliente Test",
             telefono="228 111 2233", slug=None):
    return client.post(f"/publico/{slug or n['slug']}/agendar", json={
        "prestador_id": prestador or n["luis"], "servicio_id": servicio or n["corte"],
        "fecha": fecha, "hora": hora, "cliente_nombre": nombre, "cliente_telefono": telefono,
    })


# ─── Horas libres ─────────────────────────────────────────────────────────────
def test_horas_libres_respeta_horario(client, negocio, fecha_futura):
    horas = _libres(client, negocio, fecha_futura)
    assert horas[0] == "09:00"
    assert horas[-1] == "20:30"  # corte de 30 min: el último inicio posible antes de las 21:00
    combo = _libres(client, negocio, fecha_futura, servicio=negocio["combo"])
    assert combo[-1] == "20:00"


def test_horas_libres_quita_bloqueos(client, negocio, fecha_futura, sql):
    sql("INSERT INTO bloqueos (prestador_id, inicio, fin, motivo) VALUES (%s, %s, %s, 'Salgo temprano')",
        (negocio["luis"], f"{fecha_futura} 19:00:00", f"{fecha_futura} 23:59:00"))
    horas = _libres(client, negocio, fecha_futura)
    assert "18:30" in horas and "19:00" not in horas


def test_fecha_pasada_no_tiene_horas(client, negocio):
    ayer = (date.today() - timedelta(days=2)).isoformat()
    assert _libres(client, negocio, ayer) == []


def test_servicio_que_el_prestador_no_hace(client, negocio, fecha_futura):
    r = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["mario"], "servicio_id": negocio["combo"], "fecha": fecha_futura})
    assert r.status_code == 404


# ─── Agendar ──────────────────────────────────────────────────────────────────
def test_agendar_ok_y_la_hora_desaparece(client, negocio, fecha_futura, sql):
    r = _agendar(client, negocio, fecha_futura, "10:00")
    assert r.status_code == 200, r.text
    cita = r.json()
    assert len(cita["token"]) == 32
    assert (cita["hora_inicio"], cita["hora_fin"], cita["estado"]) == ("10:00", "10:30", "activa")
    assert "10:00" not in _libres(client, negocio, fecha_futura)
    fila = sql("SELECT cliente_telefono FROM citas WHERE token = %s", (cita["token"],), uno=True)
    assert fila["cliente_telefono"] == "2281112233"  # se guarda solo con dígitos


def test_precio_historico_admite_paquetes_y_no_acepta_nulos_ni_negativos(
        client, negocio, fecha_futura, sql):
    """El importe total de un paquete válido debe caber y quedar siempre definido."""
    import mysql.connector

    respuesta = _agendar(client, negocio, fecha_futura, "10:00")
    assert respuesta.status_code == 200, respuesta.text
    token = respuesta.json()["token"]

    with pytest.raises(mysql.connector.Error):
        sql("UPDATE citas SET precio = NULL WHERE token = %s", (token,))
    with pytest.raises(mysql.connector.Error):
        sql("UPDATE citas SET precio = -1 WHERE token = %s", (token,))

    # Más de 999,999.99: supera DECIMAL(8,2), pero cabe en DECIMAL(10,2).
    sql("UPDATE citas SET precio = 2099979.00 WHERE token = %s", (token,))
    guardado = sql("SELECT precio FROM citas WHERE token = %s", (token,), uno=True)
    assert float(guardado["precio"]) == 2099979.00


def test_cita_doble_se_rechaza(client, negocio, fecha_futura):
    assert _agendar(client, negocio, fecha_futura, "11:00").status_code == 200
    assert _agendar(client, negocio, fecha_futura, "11:00").status_code == 409


def test_servicio_largo_no_se_traslapa(client, negocio, fecha_futura):
    assert _agendar(client, negocio, fecha_futura, "12:00", servicio=negocio["combo"]).status_code == 200
    # 12:30 cae dentro de la cita de 60 min (12:00–13:00)
    assert _agendar(client, negocio, fecha_futura, "12:30").status_code == 409
    # y uno largo a las 11:30 chocaría con el inicio
    assert _agendar(client, negocio, fecha_futura, "11:30", servicio=negocio["combo"]).status_code == 409
    assert _agendar(client, negocio, fecha_futura, "13:00").status_code == 200


def test_otro_prestador_si_puede_a_la_misma_hora(client, negocio, fecha_futura):
    assert _agendar(client, negocio, fecha_futura, "15:00").status_code == 200
    assert _agendar(client, negocio, fecha_futura, "15:00", prestador=negocio["mario"]).status_code == 200


def test_hora_fuera_de_la_rejilla_o_del_horario(client, negocio, fecha_futura):
    assert _agendar(client, negocio, fecha_futura, "10:15").status_code == 409
    assert _agendar(client, negocio, fecha_futura, "22:00").status_code == 409


def test_limite_de_citas_por_cliente(client, negocio, fecha_futura):
    primera = _agendar(client, negocio, fecha_futura, "10:00").json()["token"]
    assert _agendar(client, negocio, fecha_futura, "11:00").status_code == 200
    r = _agendar(client, negocio, fecha_futura, "12:00")
    assert r.status_code == 409 and "citas próximas" in r.json()["detail"]
    # otro WhatsApp sí puede
    assert _agendar(client, negocio, fecha_futura, "12:00", telefono="2289998877").status_code == 200
    # al cancelar una, se libera su lugar
    assert client.post(f"/cita/{primera}/cancelar").status_code == 200
    assert _agendar(client, negocio, fecha_futura, "13:00").status_code == 200


def test_concurrencia_limite_citas_por_cliente_no_supera_dos(
        client, negocio, fecha_futura, sql):
    """Dos prestadores no pueden aceptar a la vez la última cita permitida."""
    assert _agendar(client, negocio, fecha_futura, "10:00").status_code == 200
    codigos = _en_paralelo([
        lambda: _agendar(client, negocio, fecha_futura, "11:00"),
        lambda: _agendar(client, negocio, fecha_futura, "10:00", prestador=negocio["mario"]),
    ])
    assert codigos.count(200) == 1, codigos
    assert codigos.count(409) == 1, codigos
    total = sql(
        "SELECT COUNT(*) AS n FROM citas WHERE negocio_id = %s "
        "AND cliente_telefono = %s AND estado = 'activa' "
        "AND TIMESTAMP(fecha, hora_inicio) > NOW()",
        (negocio["id"], "2281112233"), uno=True)["n"]
    assert total == 2


@pytest.mark.parametrize("telefono", ["12345", "22811122334455", "sin numero", "1" * 100])
def test_telefono_invalido(client, negocio, fecha_futura, telefono):
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono=telefono).status_code == 422


def test_telefono_con_lada_52_se_acepta(client, negocio, fecha_futura):
    assert _agendar(client, negocio, fecha_futura, "16:00", telefono="+52 228 111 2233").status_code == 200


# ─── Aislamiento entre negocios ───────────────────────────────────────────────
def test_prestador_de_otro_negocio_se_rechaza(client, crear_negocio, fecha_futura):
    a, b = crear_negocio(), crear_negocio()
    r = _agendar(client, a, fecha_futura, "10:00", prestador=b["luis"], servicio=b["corte"])
    assert r.status_code == 404
    r = _agendar(client, a, fecha_futura, "10:00", servicio=b["corte"])
    assert r.status_code == 404


def test_negocio_inactivo_o_vencido(client, crear_negocio, fecha_futura):
    inactivo = crear_negocio(activo=0)
    vencido = crear_negocio(vence_el=(date.today() - timedelta(days=3)).isoformat())
    for n in (inactivo, vencido):
        assert _agendar(client, n, fecha_futura, "10:00").status_code == 404
        r = client.get(f"/publico/{n['slug']}/horas_libres", params={
            "prestador_id": n["luis"], "servicio_id": n["corte"], "fecha": fecha_futura})
        assert r.status_code == 404


def test_integridad_sql_impide_cita_con_prestador_o_servicio_de_otro_negocio(
        negocio, crear_negocio, sql):
    """Las FK compuestas protegen tenant incluso si una ruta futura omite validación."""
    import mysql.connector

    otro = crear_negocio()
    token = "f" * 32
    consulta = """
        INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre,
                           cliente_telefono, fecha, hora_inicio, hora_fin, token, precio)
        VALUES (%s, %s, %s, 'Intento cruzado', '2281112233',
                DATE_ADD(CURDATE(), INTERVAL 2 DAY), '10:00', '10:30', %s, 150)
    """
    with pytest.raises(mysql.connector.IntegrityError):
        sql(consulta, (negocio["id"], otro["luis"], negocio["corte"], token))
    with pytest.raises(mysql.connector.IntegrityError):
        sql(consulta, (negocio["id"], negocio["luis"], otro["corte"], token))


# ─── Ver, cancelar y reprogramar por token ────────────────────────────────────
def test_ver_cita_por_token_no_expone_telefono(client, negocio, fecha_futura):
    token = _agendar(client, negocio, fecha_futura, "10:00").json()["token"]
    r = client.get(f"/cita/{token}")
    assert r.status_code == 200
    assert "cliente_telefono" not in r.json() and r.json()["servicio"] == "Corte"


def test_token_invalido(client):
    assert client.get("/cita/" + "0" * 32).status_code == 404
    assert client.get("/cita/no-es-token").status_code == 422


def test_cancelar_libera_la_hora(client, negocio, fecha_futura):
    token = _agendar(client, negocio, fecha_futura, "17:00").json()["token"]
    r = client.post(f"/cita/{token}/cancelar")
    assert r.status_code == 200 and r.json()["estado"] == "cancelada"
    assert "17:00" in _libres(client, negocio, fecha_futura)
    assert client.post(f"/cita/{token}/cancelar").status_code == 409
    assert _agendar(client, negocio, fecha_futura, "17:00").status_code == 200


def test_reprogramar_mueve_la_cita(client, negocio, fecha_futura):
    token = _agendar(client, negocio, fecha_futura, "10:00").json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "14:00"})
    assert r.status_code == 200, r.text
    assert (r.json()["hora_inicio"], r.json()["token"]) == ("14:00", token)
    horas = _libres(client, negocio, fecha_futura)
    assert "10:00" in horas and "14:00" not in horas


def test_reprogramar_encima_de_su_propio_horario(client, negocio, fecha_futura):
    """Una cita de 60 min a las 10:00 se puede recorrer a las 10:30 (se traslapa consigo misma)."""
    token = _agendar(client, negocio, fecha_futura, "10:00", servicio=negocio["combo"]).json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "10:30"})
    assert r.status_code == 200, r.text
    assert r.json()["hora_fin"] == "11:30"


def test_reprogramar_a_hora_ocupada(client, negocio, fecha_futura):
    _agendar(client, negocio, fecha_futura, "18:00")
    token = _agendar(client, negocio, fecha_futura, "19:00").json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "18:00"})
    assert r.status_code == 409


def test_no_se_modifica_una_cita_que_ya_paso(client, negocio, sql):
    token = "a" * 31 + "1"
    ayer = (date.today() - timedelta(days=1)).isoformat()
    sql("""INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre, cliente_telefono,
                              fecha, hora_inicio, hora_fin, token, precio)
           VALUES (%s, %s, %s, 'Pasado', '2281112233', %s, '10:00', '10:30', %s, 150)""",
        (negocio["id"], negocio["luis"], negocio["corte"], ayer, token))
    assert client.post(f"/cita/{token}/cancelar").status_code == 409


# ─── Concurrencia: varias personas reservan al mismo tiempo ───────────────────
def _en_paralelo(funciones):
    resultados = [None] * len(funciones)
    salida = threading.Barrier(len(funciones))

    def correr(i, f):
        salida.wait()  # todos arrancan al mismo tiempo
        resultados[i] = f()

    hilos = [threading.Thread(target=correr, args=(i, f)) for i, f in enumerate(funciones)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return [r.status_code for r in resultados]


def test_concurrencia_misma_hora_solo_una_gana(client, negocio, fecha_futura, sql):
    codigos = _en_paralelo([
        (lambda i=i: _agendar(client, negocio, fecha_futura, "10:00", nombre=f"Cliente {i}"))
        for i in range(8)
    ])
    assert codigos.count(200) == 1, codigos
    assert codigos.count(409) == 7, codigos
    total = sql("SELECT COUNT(*) AS n FROM citas WHERE prestador_id = %s AND estado = 'activa'",
                (negocio["luis"],), uno=True)["n"]
    assert total == 1


def test_concurrencia_traslapes_solo_una_gana(client, negocio, fecha_futura, sql):
    """Horas distintas que se enciman (combo de 60 min a las 10:00 contra cortes a las 10:30):
    el UNIQUE no lo detectaría; el candado FOR UPDATE sí."""
    funciones = []
    for i in range(4):
        funciones.append(lambda i=i: _agendar(client, negocio, fecha_futura, "10:00",
                                              servicio=negocio["combo"], nombre=f"Combo {i}"))
        funciones.append(lambda i=i: _agendar(client, negocio, fecha_futura, "10:30", nombre=f"Corte {i}"))
    codigos = _en_paralelo(funciones)
    assert codigos.count(500) == 0, codigos

    citas = sql("SELECT hora_inicio, hora_fin FROM citas WHERE prestador_id = %s AND estado = 'activa' "
                "ORDER BY hora_inicio", (negocio["luis"],))
    for anterior, siguiente in zip(citas, citas[1:]):
        assert anterior["hora_fin"] <= siguiente["hora_inicio"], citas
    assert codigos.count(200) == len(citas)



def test_campo_trampa_lleno_no_agenda(client, negocio, fecha_futura, sql):
    datos = {"prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha_futura,
             "hora": "10:00", "cliente_nombre": "Bot Spam", "cliente_telefono": "2281112233"}
    r = client.post(f"/publico/{negocio['slug']}/agendar", json={**datos, "campo_extra": "http://spam.example"})
    assert r.status_code == 409
    n = sql("SELECT COUNT(*) AS n FROM citas c JOIN negocios g ON g.id = c.negocio_id WHERE g.slug = %s",
            (negocio["slug"],), uno=True)["n"]
    assert n == 0
    # con el campo vacío (lo normal) sí agenda
    assert client.post(f"/publico/{negocio['slug']}/agendar", json={**datos, "campo_extra": ""}).status_code == 200




def test_limite_diario_por_ip_y_negocio(client, negocio, crear_negocio, fecha_futura, monkeypatch):
    import routers.publico as publico
    from auth import limiter
    monkeypatch.setattr(publico, "LIMITE_DIARIO_AGENDAR", "2/day")
    monkeypatch.setattr(limiter, "enabled", True)   # en las demás pruebas está apagado
    limiter.reset()
    try:
        assert _agendar(client, negocio, fecha_futura, "10:00").status_code == 200
        assert _agendar(client, negocio, fecha_futura, "11:00", telefono="2289998877").status_code == 200
        limitada = _agendar(client, negocio, fecha_futura, "12:00", telefono="2285550000")
        assert limitada.status_code == 429
        assert limitada.headers["X-Codigo-Reserva"] == "LIMITE_DIARIO"
        # otro negocio: la misma IP cuenta aparte
        otro = crear_negocio()
        assert _agendar(client, otro, fecha_futura, "10:00").status_code == 200
    finally:
        limiter.reset()




def test_telefono_bloqueado_no_agenda(client, negocio, fecha_futura, monkeypatch):
    monkeypatch.setenv("TELEFONOS_BLOQUEADOS", "2281112233, +52 228 999 8877")
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="228 111 2233").status_code == 403
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="52 228 999 8877").status_code == 403
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="2285550000").status_code == 200




def test_numero_bloqueado_por_el_dueno_no_agenda(client, negocio, fecha_futura, sql):
    sql("INSERT INTO telefonos_bloqueados (negocio_id, telefono) VALUES (%s, %s)", (negocio["id"], "2281112233"))
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="228 111 2233").status_code == 403
    assert _agendar(client, negocio, fecha_futura, "10:00", telefono="2285550000").status_code == 200


def test_cotizacion_suma_precio_y_duracion_y_guarda_snapshot(client, negocio, fecha_futura, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    extra_id = sql(
        "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Cejas', 25, 15)",
        (negocio["id"], negocio["corte"]))
    cotizada = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": [extra_id]})
    assert cotizada.status_code == 200, cotizada.text
    assert cotizada.json()["precio"] == 175.0
    assert cotizada.json()["duracion_min"] == 45

    libres = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "cotizacion": cotizada.json()["cotizacion_token"], "fecha": fecha_futura})
    assert libres.status_code == 200, libres.text
    assert libres.json()["duracion_min"] == 45

    reserva = client.post(f"/publico/{negocio['slug']}/agendar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "cotizacion_token": cotizada.json()["cotizacion_token"], "fecha": fecha_futura,
        "hora": "10:00", "cliente_nombre": "Ana", "cliente_telefono": "2281112233"})
    assert reserva.status_code == 200, reserva.text
    assert reserva.json()["precio"] == 175.0
    cita = sql("SELECT id, precio, hora_fin FROM citas WHERE token = %s",
               (reserva.json()["token"],), uno=True)
    assert float(cita["precio"]) == 175.0
    assert str(cita["hora_fin"]) == "10:45:00"
    snapshot = sql("SELECT nombre, precio, duracion_min FROM cita_extras WHERE cita_id = %s",
                   (cita["id"],), uno=True)
    assert snapshot["nombre"] == "Cejas"
    assert float(snapshot["precio"]) == 25.0
    assert snapshot["duracion_min"] == 15

    # Cambios posteriores al catálogo no deben alterar el precio ni los extras contratados.
    sql("UPDATE servicios SET precio = 999 WHERE id = %s", (negocio["corte"],))
    sql("UPDATE servicio_extras SET nombre = 'Nuevo nombre', precio = 999, duracion_min = 90 WHERE id = %s",
        (extra_id,))
    historica = client.get(f"/cita/{reserva.json()['token']}")
    assert historica.status_code == 200, historica.text
    assert historica.json()["precio"] == 175.0
    assert historica.json()["hora_fin"] == "10:45"
    assert historica.json()["extras"] == [
        {"nombre": "Cejas", "precio": 25.0, "duracion_min": 15}
    ]


def test_cotizacion_se_invalida_si_cambia_el_extra(client, negocio, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    extra_id = sql(
        "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Barba', 50, 30)",
        (negocio["id"], negocio["corte"]))
    cotizada = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": [extra_id]})
    assert cotizada.status_code == 200, cotizada.text
    sql("UPDATE servicio_extras SET precio = 55 WHERE id = %s", (extra_id,))
    reserva = client.post(f"/publico/{negocio['slug']}/agendar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "cotizacion_token": cotizada.json()["cotizacion_token"], "fecha": "2099-01-01",
        "hora": "10:00", "cliente_nombre": "Ana", "cliente_telefono": "2281112233"})
    assert reserva.status_code == 409
    assert "cambió" in reserva.json()["detail"]


@pytest.mark.parametrize("asignacion_directa", [False, True])
def test_variante_hereda_asignacion_del_servicio_principal(
        client, negocio, fecha_futura, sql, monkeypatch, asignacion_directa):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    variante = sql(
        "INSERT INTO servicios (negocio_id, padre_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Corte degradado', 200, 45)",
        (negocio["id"], negocio["corte"]))
    if asignacion_directa:
        sql("INSERT INTO prestador_servicios (negocio_id, prestador_id, servicio_id) VALUES (%s, %s, %s)",
            (negocio["id"], negocio["luis"], variante))
    cotizada = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": variante, "extras_ids": []})
    assert cotizada.status_code == 200, cotizada.text
    assert cotizada.json()["precio"] == 200.0
    assert cotizada.json()["duracion_min"] == 45
    libres = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": variante,
        "cotizacion": cotizada.json()["cotizacion_token"], "fecha": fecha_futura})
    assert libres.status_code == 200, libres.text
    assert libres.json()["duracion_min"] == 45
    raiz = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": []})
    assert raiz.status_code == 422



def test_concurrencia_cancelacion_y_nueva_reserva_no_duplica_horario(client, negocio, fecha_futura, sql):
    """Cancelar y volver a reservar simultáneamente nunca deja dos citas activas."""
    token = _agendar(client, negocio, fecha_futura, "10:00").json()["token"]
    codigos = _en_paralelo([
        lambda: client.post(f"/cita/{token}/cancelar"),
        lambda: _agendar(client, negocio, fecha_futura, "10:00", nombre="Nuevo cliente"),
    ])
    assert codigos[0] == 200, codigos
    assert codigos[1] in (200, 409), codigos
    activas = sql(
        "SELECT COUNT(*) AS n FROM citas WHERE prestador_id = %s AND fecha = %s "
        "AND hora_inicio = '10:00' AND estado = 'activa'",
        (negocio["luis"], fecha_futura), uno=True)["n"]
    assert activas <= 1
    estado_anterior = sql("SELECT estado FROM citas WHERE token = %s", (token,), uno=True)["estado"]
    assert estado_anterior == "cancelada"


def test_concurrencia_reprogramacion_y_reserva_destino_solo_una_ocupa_horario(
        client, negocio, fecha_futura, sql):
    """La reserva nueva y la reprogramación compiten por el mismo prestador/horario."""
    token = _agendar(client, negocio, fecha_futura, "10:00").json()["token"]
    codigos = _en_paralelo([
        lambda: client.post(f"/cita/{token}/reprogramar",
                            json={"version_esperada": 0, "fecha": fecha_futura, "hora": "14:00"}),
        lambda: _agendar(client, negocio, fecha_futura, "14:00", nombre="Reserva concurrente"),
    ])
    assert codigos.count(200) == 1, codigos
    assert codigos.count(409) == 1, codigos
    activas = sql(
        "SELECT COUNT(*) AS n FROM citas WHERE prestador_id = %s AND fecha = %s "
        "AND hora_inicio = '14:00' AND estado = 'activa'",
        (negocio["luis"], fecha_futura), uno=True)["n"]
    assert activas == 1


def test_cotizacion_no_se_puede_reutilizar_en_otro_negocio(
        client, negocio, crear_negocio, monkeypatch, fecha_futura, sql):
    """Una cotización firmada queda vinculada al negocio que la emitió."""
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    otro = crear_negocio()
    cotizada = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": []})
    assert cotizada.status_code == 200, cotizada.text
    token = cotizada.json()["cotizacion_token"]

    disponibilidad = client.get(f"/publico/{otro['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "cotizacion": token, "fecha": fecha_futura})
    assert disponibilidad.status_code == 422

    reserva = client.post(f"/publico/{otro['slug']}/agendar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "cotizacion_token": token, "fecha": fecha_futura, "hora": "10:00",
        "cliente_nombre": "Ana", "cliente_telefono": "2281112233"})
    assert reserva.status_code == 422
    assert sql("SELECT COUNT(*) AS n FROM citas WHERE negocio_id = %s", (otro["id"],), uno=True)["n"] == 0


def test_cotizacion_no_se_puede_reutilizar_con_otro_servicio(
        client, negocio, monkeypatch, fecha_futura):
    """La cotización no autoriza cambiar el servicio después de consultar el precio."""
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    cotizada = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": []})
    assert cotizada.status_code == 200, cotizada.text
    token = cotizada.json()["cotizacion_token"]

    disponibilidad = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["combo"],
        "cotizacion": token, "fecha": fecha_futura})
    assert disponibilidad.status_code == 422

    reserva = client.post(f"/publico/{negocio['slug']}/agendar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["combo"],
        "cotizacion_token": token, "fecha": fecha_futura, "hora": "10:00",
        "cliente_nombre": "Ana", "cliente_telefono": "2281112233"})
    assert reserva.status_code == 422



def test_disponibilidad_exige_elegir_variante_si_el_servicio_tiene_hijas(
        client, negocio, fecha_futura, sql):
    variante = sql(
        "INSERT INTO servicios (negocio_id, padre_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Corte degradado', 200, 45)",
        (negocio["id"], negocio["corte"]))
    respuesta = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha_futura,
    })
    assert respuesta.status_code == 422
    assert "variante" in respuesta.json()["detail"]


def test_disponibilidad_revalida_servicio_cuando_la_cotizacion_sigue_vigente(
        client, negocio, fecha_futura, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    cotizada = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "extras_ids": [],
    })
    assert cotizada.status_code == 200, cotizada.text

    sql("UPDATE servicios SET activo = 0 WHERE id = %s", (negocio["corte"],))
    respuesta = client.get(f"/publico/{negocio['slug']}/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "cotizacion": cotizada.json()["cotizacion_token"], "fecha": fecha_futura,
    })
    assert respuesta.status_code == 404


def test_extra_de_otro_negocio_no_se_acepta_en_cotizacion(
        client, negocio, crear_negocio, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-prueba-segura-de-48-caracteres-123")
    otro = crear_negocio()
    extra_otro = sql(
        "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Extra ajeno', 50, 15)",
        (otro["id"], otro["corte"]),
    )
    respuesta = client.post(f"/publico/{negocio['slug']}/cotizar", json={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "extras_ids": [extra_otro],
    })
    assert respuesta.status_code == 422


# ─── Contención real en MySQL (solo schema aislado de pruebas) ─────────────────
def _conexion_mysql_test():
    """Conexión directa al esquema aislado de pruebas, nunca a configuración de producción."""
    import os
    return mysql.connector.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        autocommit=False,
    )


def test_mysql_deadlock_real_devuelve_codigo_1213(negocio, sql):
    """Provoca un ciclo real de locks entre dos transacciones InnoDB."""
    from concurrent.futures import ThreadPoolExecutor
    barrera = threading.Barrier(2)
    primero = negocio["id"]

    # El segundo registro se crea solo en el esquema efímero.
    segundo = sql(
        "INSERT INTO negocios (nombre, slug, whatsapp, activo) VALUES (%s, %s, %s, 1)",
        ("Negocio deadlock", f"deadlock-{primero}", f"52999{primero:06d}")
    )

    def transaccion(id_bloqueado, id_solicitado):
        conexion = _conexion_mysql_test()
        cursor = conexion.cursor()
        try:
            conexion.start_transaction(isolation_level="READ COMMITTED")
            cursor.execute("SET SESSION innodb_lock_wait_timeout = 5")
            cursor.execute("SELECT id FROM negocios WHERE id = %s FOR UPDATE", (id_bloqueado,))
            cursor.fetchone()  # consumir SELECT antes de ejecutar el segundo bloqueo
            barrera.wait(timeout=5)
            cursor.execute("UPDATE negocios SET nombre = nombre WHERE id = %s", (id_solicitado,))
            conexion.commit()
            return None
        except mysql.connector.Error as exc:
            conexion.rollback()
            return (exc.errno, str(exc), type(exc).__name__)
        finally:
            cursor.close()
            conexion.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        a = executor.submit(transaccion, primero, segundo)
        b = executor.submit(transaccion, segundo, primero)
        resultados = [a.result(timeout=10), b.result(timeout=10)]

    assert sum(isinstance(r, tuple) and r[0] == 1213 for r in resultados) == 1, resultados
    assert resultados.count(None) == 1, resultados


def test_mysql_lock_wait_timeout_real_devuelve_codigo_1205(negocio):
    """Una segunda transacción espera un lock retenido hasta agotar su timeout."""
    import time

    conexion_bloqueadora = _conexion_mysql_test()
    cursor_bloqueadora = conexion_bloqueadora.cursor()
    conexion_espera = _conexion_mysql_test()
    cursor_espera = conexion_espera.cursor()
    iniciado = threading.Event()
    resultado = []

    try:
        conexion_bloqueadora.start_transaction(isolation_level="READ COMMITTED")
        cursor_bloqueadora.execute(
            "SELECT id FROM negocios WHERE id = %s FOR UPDATE", (negocio["id"],)
        )
        cursor_espera.execute("SET SESSION innodb_lock_wait_timeout = 2")
        conexion_espera.start_transaction(isolation_level="READ COMMITTED")

        def esperar_lock():
            try:
                iniciado.set()
                cursor_espera.execute(
                    "SELECT id FROM negocios WHERE id = %s FOR UPDATE", (negocio["id"],)
                )
                resultado.append(None)
            except mysql.connector.Error as exc:
                resultado.append(exc.errno)
            finally:
                conexion_espera.rollback()

        hilo = threading.Thread(target=esperar_lock)
        hilo.start()
        assert iniciado.wait(timeout=3)
        time.sleep(2.5)
        conexion_bloqueadora.rollback()
        hilo.join(timeout=5)

        assert not hilo.is_alive(), "La espera de lock no terminó dentro del límite"
        assert resultado == [1205], resultado
    finally:
        conexion_bloqueadora.rollback()
        conexion_espera.rollback()
        cursor_bloqueadora.close()
        cursor_espera.close()
        conexion_bloqueadora.close()
        conexion_espera.close()


def test_reserva_y_reprogramacion_publicas_con_fin_a_medianoche(
        client, negocio, fecha_futura, sql):
    from datetime import timedelta

    fecha = date.fromisoformat(fecha_futura)
    siguiente = fecha + timedelta(days=1)
    sql("UPDATE horarios SET hora_fin = '24:00:00' WHERE prestador_id = %s", (negocio["luis"],))
    r = _agendar(client, negocio, fecha_futura, "23:30")
    assert r.status_code == 200, r.text
    assert r.json()["hora_fin"] == "24:00"
    token = r.json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"version_esperada": 0, "fecha": siguiente.isoformat(), "hora": "23:30"})
    assert r.status_code == 200, r.text
    assert sql("SELECT fecha, hora_fin FROM citas WHERE token = %s", (token,), uno=True) == {
        "fecha": siguiente, "hora_fin": timedelta(days=1),
    }


@pytest.mark.parametrize("panel", [False, True])
@pytest.mark.parametrize("precio,minutos", [(240, 30), (150, 45)])
def test_reconfirmar_sin_extras(client, negocio, dueno, sql, fecha_futura, monkeypatch, panel, precio, minutos):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-pruebas-de-cotizacion-distinta-del-jwt")
    base = "/panel" if panel else f"/publico/{negocio['slug']}"
    ruta = base + ("/citas" if panel else "/agendar")
    headers = dueno["headers"] if panel else {}
    seleccion = {"prestador_id": negocio["luis"], "servicio_id": negocio["corte"]}
    datos = dict(seleccion, fecha=fecha_futura, hora="11:00", cliente_nombre="Ana", cliente_telefono="2281112233")
    anterior = client.post(base + "/cotizar", json=seleccion, headers=headers).json()
    assert (anterior["precio"], anterior["duracion_min"]) == (150, 30)
    sql("UPDATE servicios SET precio=%s, duracion_min=%s WHERE id=%s", (precio, minutos, negocio["corte"]))
    datos["cotizacion_token"] = anterior["cotizacion_token"]
    assert client.post(ruta, json=datos, headers=headers).status_code == 409
    assert not sql("SELECT id FROM citas WHERE negocio_id=%s", (negocio["id"],))
    nueva = client.post(base + "/cotizar", json=seleccion, headers=headers).json()
    assert (nueva["precio"], nueva["duracion_min"]) == (precio, minutos)
    datos["cotizacion_token"] = nueva["cotizacion_token"]
    assert client.post(ruta, json=datos, headers=headers).status_code == 200
    assert sql("SELECT precio, TIME_TO_SEC(TIMEDIFF(hora_fin, hora_inicio)) AS segundos "
               "FROM citas WHERE negocio_id=%s", (negocio["id"],)) == [{"precio": precio, "segundos": minutos * 60}]

def test_causas_reserva_estables_y_visibles_desde_el_navegador(client, negocio, fecha_futura, monkeypatch):
    monkeypatch.setenv("TELEFONOS_BLOQUEADOS", "2280001111")
    assert _agendar(client, negocio, fecha_futura, "10:00").status_code == 200
    assert _agendar(client, negocio, fecha_futura, "11:00").status_code == 200
    for prestador, servicio, telefono, estado, codigo in [
        ("mario", "combo", "2289999999", 404, "SERVICIO_NO_DISPONIBLE"),
        ("luis", "corte", "2280001111", 403, "CONTACTAR_NEGOCIO"),
        ("luis", "corte", "2289999999", 409, "HORA_OCUPADA"),
        ("luis", "corte", "2281112233", 409, "LIMITE_CITAS"),
    ]:
        r = client.post(f"/publico/{negocio['slug']}/agendar", headers={"Origin": "http://localhost:5500"}, json={
            "prestador_id": negocio[prestador], "servicio_id": negocio[servicio], "fecha": fecha_futura,
            "hora": "10:00", "cliente_nombre": "Prueba", "cliente_telefono": telefono})
        assert r.status_code == estado
        assert r.headers["X-Codigo-Reserva"] == codigo
        assert "x-codigo-reserva" in r.headers["access-control-expose-headers"].lower()
        assert "retry-after" in r.headers["access-control-expose-headers"].lower()


def test_cita_distingue_profesionales_homonimos_con_referencia_publica(client, negocio, fecha_futura, sql):
    sql("UPDATE prestadores SET nombre='Luis' WHERE id=%s", (negocio["mario"],))
    catalogo = client.get(f"/publico/{negocio['slug']}").json()["prestadores"]
    assert len([p for p in catalogo if p["nombre"] == "Luis"]) == 2
    reserva = _agendar(client, negocio, fecha_futura, "10:00", prestador=negocio["mario"]).json()
    ruta = f"/cita/{reserva['token']}"
    ficha = client.get(ruta).json()
    movida = client.post(ruta + "/reprogramar", json={"version_esperada": 0, "fecha": fecha_futura, "hora": "12:00"}).json()
    for datos in (reserva, ficha, movida):
        assert datos["prestador_id"] == negocio["mario"]
        assert not {"cliente_telefono", "negocio_id", "id", "servicio_id"} & datos.keys()


@pytest.mark.parametrize("panel", [False, True])
def test_cotizacion_maxima_unicode_de_ida_y_vuelta(client, negocio, dueno, fecha_futura, sql, monkeypatch, panel):
    from cotizaciones import leer_cotizacion

    monkeypatch.setenv("COTIZACION_SECRET", "clave-sintetica-para-cotizaciones-de-prueba")
    base = "/panel" if panel else f"/publico/{negocio['slug']}"
    headers = dueno["headers"] if panel else {}
    seleccion = {"prestador_id": negocio["luis"], "servicio_id": negocio["corte"]}
    nombres = [chr(0x1F600 + i) * 80 for i in range(20)]
    ids = [sql("INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
               "VALUES (%s, %s, %s, 1, 0)", (negocio["id"], negocio["corte"], n)) for n in nombres]
    r = client.post(base + "/cotizar", headers=headers, json=dict(seleccion, extras_ids=ids))
    assert r.status_code == 200 and r.json()["precio"] == 170 and r.json()["duracion_min"] == 30
    assert [e["nombre"] for e in r.json()["extras"]] == nombres
    token = r.json()["cotizacion_token"]
    params = dict(seleccion, cotizacion=token, fecha=fecha_futura)
    horas = client.get(base + "/horas_libres", params=params, headers=headers)
    assert horas.status_code == 200, (horas.status_code, len(token))
    assert len(str(horas.request.url)) < 1500 and "11:00" in horas.json()["horas"]
    datos = leer_cotizacion(token)
    assert datos["extras_ids"] == ids and datos["version_catalogo"] and "extras" not in datos
    reserva = dict(seleccion, cotizacion_token=token, fecha=fecha_futura, hora="11:00",
                   cliente_nombre="Ana", cliente_telefono="2281112233")
    ruta = base + ("/citas" if panel else "/agendar")
    respuesta = client.post(ruta, headers=headers, json=reserva)
    assert respuesta.status_code == 200
    assert [fila["nombre"] for fila in sql("SELECT nombre FROM cita_extras WHERE negocio_id=%s ORDER BY extra_id",
                                          (negocio["id"],))] == nombres
    sql("UPDATE servicio_extras SET nombre='Otro' WHERE id=%s", (ids[0],))
    assert client.get(base + "/horas_libres", params=params, headers=headers).status_code == 409
    assert client.post(ruta, headers=headers, json=dict(reserva, hora="12:00")).status_code == 409


def test_cotizacion_anterior_sigue_vigente_y_se_revalida(client, negocio, fecha_futura, sql, monkeypatch):
    from cotizaciones import crear_cotizacion

    monkeypatch.setenv("COTIZACION_SECRET", "clave-sintetica-para-cotizaciones-de-prueba")
    extra = sql("INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
                "VALUES (%s,%s,'Barba',10,5)", (negocio["id"], negocio["corte"]))
    token = crear_cotizacion(dict(negocio_id=negocio["id"], prestador_id=negocio["luis"],
        servicio_id=negocio["corte"], raiz_id=negocio["corte"], precio_base="150.00", duracion_base=30,
        precio_total="160.00", duracion_min=35, extras=[dict(id=extra, nombre="Barba", precio="10.00", duracion_min=5)]))
    params = dict(prestador_id=negocio["luis"], cotizacion=token, fecha=fecha_futura)
    ruta = f"/publico/{negocio['slug']}/horas_libres"
    assert client.get(ruta, params=params).json()["duracion_min"] == 35
    sql("UPDATE servicio_extras SET precio=15 WHERE id=%s", (extra,))
    assert client.get(ruta, params=params).status_code == 409


def test_m10_limites_de_reserva_y_cambio_por_canal(client, negocio, dueno):
    from disponibilidad import ahora_mx
    hoy = ahora_mx().date()
    d29, d30, d60, d61 = [(hoy + timedelta(days=n)).isoformat() for n in (29, 30, 60, 61)]
    h = dueno["headers"]
    assert client.get(f"/publico/{negocio['slug']}").json()["max_dias_adelante"] == 29
    assert client.get("/yo", headers=h).json()["max_dias_adelante"] == 60
    assert _libres(client, negocio, d29) and not _libres(client, negocio, d30)
    assert _agendar(client, negocio, d30, "10:00").status_code == 409
    token = _agendar(client, negocio, d29, "10:00").json()["token"]
    assert not client.get(f"/cita/{token}/horas_libres", params={"fecha": d30}).json()["horas"]
    mover = {"version_esperada": 0, "fecha": d30, "hora": "11:00"}
    assert client.post(f"/cita/{token}/reprogramar", json=mover).status_code == 409
    datos = {"prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": d60}
    assert "10:00" in client.get("/panel/horas_libres", params=datos, headers=h).json()["horas"]
    datos.update(hora="10:00", cliente_nombre="Cliente de prueba")
    cita = client.post("/panel/citas", json=datos, headers=h).json()
    url = f"/panel/citas/{cita['id']}/reprogramar"
    assert client.put(url, json=dict(mover, fecha=d61), headers=h).status_code == 409
    assert client.put(url, json=mover, headers=h).status_code == 200


@pytest.mark.parametrize("inicio,fin", [("10:00", "10:45"), ("10:30", "11:15")])
def test_m10_solo_agrega_el_fin_de_cita_si_cabe_el_servicio(client, negocio, fecha_futura, sql, inicio, fin):
    sql("UPDATE servicios SET duracion_min = 45 WHERE id = %s", (negocio["corte"],))
    assert _agendar(client, negocio, fecha_futura, inicio).status_code == 200
    assert _agendar(client, negocio, fecha_futura, "12:00", telefono="2281112234").status_code == 200
    horas = _libres(client, negocio, fecha_futura)
    assert [h for h in horas if h.endswith((":15", ":45"))] == [fin, "12:45"]
    assert "11:15" not in _libres(client, negocio, fecha_futura, servicio=negocio["combo"])
    assert _agendar(client, negocio, fecha_futura, fin, telefono="2281112235").status_code == 200
