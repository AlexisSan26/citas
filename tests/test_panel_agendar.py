"""Agendar y reprogramar desde el panel."""


def _cita(n, fecha, hora="10:00", **extra):
    return {"prestador_id": n["luis"], "servicio_id": n["combo"], "fecha": fecha, "hora": hora,
            "cliente_nombre": "Juan Pérez", **extra}


def test_agendar_sin_telefono_y_sin_traslapes(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    assert client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h).status_code == 200
    r = client.post("/panel/citas", json=_cita(negocio, fecha_futura, "10:30"), headers=h)
    assert r.status_code == 409
    assert client.get(f"/panel/recordatorios?fecha={fecha_futura}", headers=h).json() == []


def test_reprogramar(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    id_cita = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h).json()["id"]
    r = client.put(f"/panel/citas/{id_cita}/reprogramar",
                   json={"version_esperada": 0, "fecha": fecha_futura, "hora": "10:30"}, headers=h)   # se traslapa consigo misma: permitido
    assert r.status_code == 200
    agenda = client.get(f"/panel/agenda?fecha={fecha_futura}", headers=h).json()
    assert agenda[0]["hora_inicio"] == "10:30"


def test_no_toca_otro_negocio(client, negocio, dueno, crear_negocio, crear_usuario, fecha_futura):
    otro = crear_usuario(crear_negocio()["id"])["headers"]
    r = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=otro)
    assert r.status_code == 404
    id_cita = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=dueno["headers"]).json()["id"]
    r = client.put(f"/panel/citas/{id_cita}/reprogramar",
                   json={"version_esperada": 0, "fecha": fecha_futura, "hora": "12:00"}, headers=otro)
    assert r.status_code == 404



def test_avisa_citas_afectadas(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    base = f"/panel/prestadores/{negocio['luis']}"
    client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h)   # 10:00 a 11:00

    def horario(inicio, fin):
        rangos = [{"dia_semana": d, "hora_inicio": inicio, "hora_fin": fin} for d in range(7)]
        return client.put(f"{base}/horarios", json=dict(rangos=rangos, version_esperada=client.get(f"{base}/horarios", headers=h).json()), headers=h).json()["citas_en_conflicto"]

    assert horario("10:00", "11:00") == []
    assert len(horario("10:30", "20:00")) == 1

    def activo(valor):
        datos = {"nombre": "Luis", "activo": valor, "servicio_ids": [negocio["combo"]]}
        return client.put(base, json=datos, headers=h).json()["citas_en_conflicto"]

    assert activo(True) == []
    assert [c["cliente_nombre"] for c in activo(False)] == ["Juan Pérez"]


def test_la_cita_conserva_precio_y_duracion(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    id_cita = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=h).json()["id"]  # 220, 60 min
    nuevo = {"nombre": "Corte + barba", "precio": 300, "duracion_min": 90}
    assert client.put(f"/panel/servicios/{negocio['combo']}", json=nuevo, headers=h).status_code == 200
    mover = {"version_esperada": 0, "fecha": fecha_futura, "hora": "12:00"}
    assert client.put(f"/panel/citas/{id_cita}/reprogramar", json=mover, headers=h).status_code == 200
    cita = client.get(f"/panel/agenda?fecha={fecha_futura}", headers=h).json()[0]
    assert (cita["precio"], cita["hora_fin"]) == (220, "13:00")


def test_guardar_horarios_espera_el_candado_de_reservas(client, negocio, dueno):
    """Cambiar horarios debe serializarse con una reserva que ya bloqueó al prestador."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from database import conectar_bd

    conexion = conectar_bd()
    cursor = conexion.cursor()
    iniciado = threading.Event()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        conexion.start_transaction()
        cursor.execute("SELECT id FROM prestadores WHERE id = %s FOR UPDATE", (negocio["luis"],))
        assert cursor.fetchone()

        rangos = [
            {"dia_semana": dia, "hora_inicio": "10:00", "hora_fin": "18:00"}
            for dia in range(7)
        ]

        def cambiar_horario():
            iniciado.set()
            return client.put(
                f"/panel/prestadores/{negocio['luis']}/horarios",
                json=dict(rangos=rangos, version_esperada=client.get(
                    f"/panel/prestadores/{negocio['luis']}/horarios", headers=dueno["headers"]).json()),
                headers=dueno["headers"],
            )

        futuro = executor.submit(cambiar_horario)
        assert iniciado.wait(timeout=2)
        time.sleep(0.2)  # da tiempo al endpoint para llegar a la operación SQL
        # Si el endpoint no toma el mismo lock, terminaría antes del commit.
        assert not futuro.done()
        conexion.commit()
        respuesta = futuro.result(timeout=5)
        assert respuesta.status_code == 200, respuesta.text
    finally:
        if conexion.is_connected():
            conexion.rollback()
        cursor.close()
        conexion.close()
        executor.shutdown(wait=True)


def test_actualizar_prestador_espera_el_candado_de_reservas(
        client, negocio, dueno, fecha_futura, sql, monkeypatch):
    """Desactivar o cambiar servicios del prestador debe serializarse con una reserva."""
    import secrets
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from database import conectar_bd

    from routers import panel

    bloqueo = panel._bloquear_prestador
    esperando = threading.Event()

    def bloquear(*args):
        esperando.set()
        return bloqueo(*args)

    monkeypatch.setattr(panel, "_bloquear_prestador", bloquear)
    previa = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=dueno["headers"])
    assert previa.status_code == 200
    conexion = conectar_bd()
    cursor = conexion.cursor()
    iniciado = threading.Event()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        conexion.start_transaction()
        cursor.execute("SELECT id FROM prestadores WHERE id = %s FOR UPDATE", (negocio["luis"],))
        assert cursor.fetchone()

        cursor.execute("""
            INSERT INTO citas (negocio_id, prestador_id, servicio_id, precio, cliente_nombre, cliente_telefono,
                               fecha, hora_inicio, hora_fin, token)
            VALUES (%s, %s, %s, 220, 'Ana', '', %s, '12:00', '13:00', %s)
        """, (negocio["id"], negocio["luis"], negocio["combo"], fecha_futura, secrets.token_hex(16)))
        concurrente = cursor.lastrowid

        datos = {"nombre": "Luis", "activo": False, "servicio_ids": [negocio["combo"]]}

        def actualizar():
            iniciado.set()
            return client.put(
                f"/panel/prestadores/{negocio['luis']}",
                json=datos,
                headers=dueno["headers"],
            )

        futuro = executor.submit(actualizar)
        assert iniciado.wait(timeout=2)
        assert esperando.wait(timeout=2)
        time.sleep(0.2)
        assert not futuro.done()
        conexion.commit()
        respuesta = futuro.result(timeout=5)
        assert respuesta.status_code == 200, respuesta.text
        activas = sql("SELECT id FROM citas WHERE negocio_id=%s AND prestador_id=%s "
                      "AND fecha=%s AND estado='activa' ORDER BY hora_inicio",
                      (negocio["id"], negocio["luis"], fecha_futura))
        ids = [c["id"] for c in activas]
        assert ids == [previa.json()["id"], concurrente]
        assert [c["id"] for c in respuesta.json()["citas_en_conflicto"]] == ids
    finally:
        if conexion.is_connected():
            conexion.rollback()
        cursor.close()
        conexion.close()
        executor.shutdown(wait=True)


def test_actualizar_servicio_espera_el_candado_del_prestador(client, negocio, dueno):
    """Cambiar precio/duración de un servicio espera a que termine la reserva."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from database import conectar_bd

    conexion = conectar_bd()
    cursor = conexion.cursor()
    iniciado = threading.Event()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        conexion.start_transaction()
        cursor.execute("SELECT id FROM prestadores WHERE id = %s FOR UPDATE", (negocio["luis"],))
        assert cursor.fetchone()

        datos = {
            "nombre": "Corte + barba actualizado",
            "precio": 250,
            "duracion_min": 75,
            "activo": True,
        }

        def actualizar():
            iniciado.set()
            return client.put(
                f"/panel/servicios/{negocio['combo']}",
                json=datos,
                headers=dueno["headers"],
            )

        futuro = executor.submit(actualizar)
        assert iniciado.wait(timeout=2)
        time.sleep(0.2)
        assert not futuro.done()
        conexion.commit()
        respuesta = futuro.result(timeout=5)
        assert respuesta.status_code == 200, respuesta.text
    finally:
        if conexion.is_connected():
            conexion.rollback()
        cursor.close()
        conexion.close()
        executor.shutdown(wait=True)


def test_disponibilidad_panel_exige_variante_y_hereda_asignacion(
        client, negocio, dueno, fecha_futura, sql):
    variante = sql(
        "INSERT INTO servicios (negocio_id, padre_id, nombre, precio, duracion_min) "
        "VALUES (%s, %s, 'Corte degradado', 200, 45)",
        (negocio["id"], negocio["corte"]),
    )
    base = "/panel/horas_libres"
    params = {"prestador_id": negocio["luis"], "fecha": fecha_futura}
    padre = client.get(base, params={**params, "servicio_id": negocio["corte"]},
                       headers=dueno["headers"])
    assert padre.status_code == 422
    elegida = client.get(base, params={**params, "servicio_id": variante},
                         headers=dueno["headers"])
    assert elegida.status_code == 200, elegida.text


def test_disponibilidad_panel_no_usa_cita_ajena_a_la_seleccion(
        client, negocio, dueno, fecha_futura):
    headers = dueno["headers"]
    id_cita = client.post("/panel/citas", json=_cita(negocio, fecha_futura), headers=headers).json()["id"]
    respuesta = client.get("/panel/horas_libres", params={
        "prestador_id": negocio["luis"], "servicio_id": negocio["corte"],
        "fecha": fecha_futura, "cita_id": id_cita,
    }, headers=headers)
    assert respuesta.status_code == 422


def test_horas_panel_respetan_la_cotizacion_y_rechazan_la_cita_inactiva(
        client, negocio, dueno, fecha_futura, sql, monkeypatch):
    headers = dueno["headers"]
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-pruebas-de-cotizacion-distinta-del-jwt")
    extra = sql("INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
                "VALUES (%s, %s, 'Extra', 25, 30)", (negocio["id"], negocio["combo"]))
    seleccion = {"prestador_id": negocio["luis"], "servicio_id": negocio["combo"]}
    cotizada = client.post("/panel/cotizar", headers=headers, json={**seleccion, "extras_ids": [extra]})
    assert cotizada.status_code == 200, cotizada.text
    token = cotizada.json()["cotizacion_token"]
    params = {**seleccion, "fecha": fecha_futura}
    base = client.get("/panel/horas_libres", params=params, headers=headers)
    completa = client.get("/panel/horas_libres", params={**params, "cotizacion": token}, headers=headers)
    assert "20:00" in base.json()["horas"]
    assert completa.status_code == 200, completa.text
    assert "20:00" not in completa.json()["horas"]
    r = client.post("/panel/citas", headers=headers, json=_cita(
        negocio, fecha_futura, "19:30", cotizacion_token=token))
    assert r.status_code == 200, r.text
    cita_id = r.json()["id"]
    assert r.json()["cita"] == client.get(f"/panel/agenda?fecha={fecha_futura}", headers=headers).json()[0]
    assert sql("SELECT hora_fin FROM citas WHERE id = %s", (cita_id,), uno=True)["hora_fin"].total_seconds() == 21 * 3600
    cancelada = client.put(f"/panel/citas/{cita_id}/estado", headers=headers, json={"estado": "cancelada"})
    assert cancelada.status_code == 200, cancelada.text
    horas = client.get("/panel/horas_libres", params={**params, "cita_id": cita_id}, headers=headers)
    assert horas.status_code == 409


def test_guardar_devuelve_la_tarjeta_y_mover_devuelve_el_horario_confirmado(client, negocio, dueno, fecha_futura):
    h = dueno["headers"]
    ruta = f"/panel/agenda?fecha={fecha_futura}"
    datos = _cita(negocio, fecha_futura, cliente_telefono="2281234567")
    creado = client.post("/panel/citas", json=datos, headers=h).json()
    tarjeta = creado["cita"]
    assert tarjeta["id"] == creado["id"]
    assert tarjeta == client.get(ruta, headers=h).json()[0]
    mover = dict(version_esperada=tarjeta["version"], fecha=fecha_futura, hora="13:00")
    cambio = client.put(f"/panel/citas/{tarjeta['id']}/reprogramar", json=mover, headers=h).json()
    assert {**tarjeta, **cambio["horario"]} == client.get(ruta, headers=h).json()[0]
    assert cambio["horario"]["version"] == 1
