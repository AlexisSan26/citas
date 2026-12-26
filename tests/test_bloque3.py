"""Regresiones de citas en MySQL desechable."""
import pytest


def datos_cita(n, fecha, hora="10:00"):
    return dict(servicio_id=n["corte"], prestador_id=n["luis"], fecha=fecha, hora=hora,
                cliente_nombre="Prueba", cliente_telefono="2281112233")


def reservar(client, n, fecha, sql, **cambios):
    datos = {**datos_cita(n, fecha), **cambios}
    r = client.post(f"/publico/{n['slug']}/agendar", json=datos)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    fila = sql("SELECT id FROM citas WHERE token=%s", (token,), uno=True)
    return f"/cita/{token}", f"/panel/citas/{fila['id']}"


def test_m03_mismo_inicio_conserva_recordatorio_y_no_avisa(client, negocio, fecha_futura, sql, dueno, monkeypatch):
    import push
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    token = publica.split("/")[-1]
    sql("UPDATE citas SET recordatorio_enviado=1 WHERE token=%s", (token,))
    avisos = []
    monkeypatch.setattr(push, "avisar_cita_reprogramada", lambda *args: avisos.append(args))
    datos = {"version_esperada": 0, "fecha": fecha_futura, "hora": "10:00"}
    for r in (client.post(publica + "/reprogramar", json=datos),
              client.put(panel + "/reprogramar", headers=dueno["headers"], json=datos)):
        assert r.status_code == 200 and r.json()["sin_cambios"]
    assert sql("SELECT recordatorio_enviado FROM citas WHERE token=%s", (token,), uno=True)["recordatorio_enviado"]
    assert not avisos


@pytest.mark.parametrize("dias", [-1, 0, 1])
def test_m25_origen_y_movimientos(client, negocio, fecha_futura, sql, dueno, dias):
    from datetime import timedelta
    from disponibilidad import ahora_mx
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    origen = ahora_mx().date() + timedelta(days=dias)
    token = publica.split("/")[-1]
    sql("UPDATE citas SET fecha=%s WHERE token=%s", (origen, token))
    mover = {"version_esperada": 0, "fecha": fecha_futura, "hora": "12:00"}
    def enviar():
        return client.put(panel + "/reprogramar", headers=dueno["headers"], json=mover)
    r = enviar()
    if dias <= 0:
        assert r.status_code == 409
        mover["confirmar_hoy"] = True
        r = enviar()
    historial = sql("SELECT * FROM movimientos_cita WHERE negocio_id=%s", (negocio["id"],))
    if dias < 0:
        assert r.status_code == 409 and not historial
        assert sql("SELECT fecha FROM citas WHERE token=%s", (token,), uno=True)["fecha"] == origen
    else:
        assert r.status_code == 200 and len(historial) == 1
        assert historial[0]["fecha_anterior"] == origen and str(historial[0]["hora_anterior"]) == "10:00:00"


@pytest.mark.parametrize("global_", [True, False])
def test_m26_bloqueo_y_desbloqueo(client, negocio, fecha_futura, sql, dueno, monkeypatch, global_):
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    def bloqueo(valor):
        if global_:
            monkeypatch.setenv("TELEFONOS_BLOQUEADOS", "+52 2281112233" if valor else "")
        elif valor:
            sql("INSERT INTO telefonos_bloqueados (negocio_id, telefono) VALUES (%s, '2281112233')", (negocio["id"],))
        else:
            sql("DELETE FROM telefonos_bloqueados WHERE negocio_id=%s", (negocio["id"],))
    bloqueo(True)
    horas = publica + "/horas_libres?fecha=" + fecha_futura
    mover = {"version_esperada": 0, "fecha": fecha_futura, "hora": "12:00"}
    assert client.get(publica).json()["permite_reprogramar"] is False
    assert client.get(horas).status_code == 403
    assert client.post(publica + "/reprogramar", json=mover).status_code == 403
    assert client.put(panel + "/reprogramar", json=mover, headers=dueno["headers"]).status_code == 200
    bloqueo(False)
    assert client.get(horas).status_code == 200
    mover["version_esperada"] = client.get(publica).json()["version"]
    mover["hora"] = "14:00"
    assert client.post(publica + "/reprogramar", json=mover).status_code == 200
    bloqueo(True)
    assert client.post(publica + "/cancelar").status_code == 200


@pytest.mark.parametrize("retirar", ["raiz", "variante", "asignacion"])
def test_m01_conserva_compromiso_y_rechaza_alta(client, negocio, fecha_futura, sql, dueno, retirar):
    n, h = negocio, dueno["headers"]
    variante = sql("INSERT INTO servicios (negocio_id,padre_id,nombre,precio,duracion_min) VALUES (%s,%s,'Largo',100,45)",
                   (n["id"], n["corte"]))
    publica, panel = reservar(client, n, fecha_futura, sql, servicio_id=variante)
    persona = f"/panel/prestadores/{n['luis']}"
    if retirar == "asignacion":
        ruta, cuerpo = persona, dict(nombre="Luis", servicio_ids=[n["combo"]])
    else:
        ruta = f"/panel/servicios/{n['corte']}" if retirar == "raiz" else f"/panel/servicios/variantes/{variante}"
        cuerpo = dict(nombre="Servicio", precio=100, duracion_min=45, activo=False)
    aviso = client.put(ruta, headers=h, json=cuerpo)
    assert aviso.status_code == 409
    detalle = aviso.json()["detail"]
    assert detalle["cantidad"] == 1 and "Prueba" in detalle["citas"][0]
    assert client.put(ruta, headers=h, json={**cuerpo, "confirmar_afectadas": detalle["firma"]}).status_code == 200
    alta = dict(datos_cita(n, fecha_futura, "16:00"), servicio_id=variante)
    assert client.post(f"/publico/{n['slug']}/agendar", json=alta).status_code == 404
    assert client.post("/panel/citas", headers=h, json=alta).status_code == 404
    assert client.get(publica + "/horas_libres?fecha=" + fecha_futura).status_code == 200
    assert client.post(publica + "/reprogramar", json=dict(version_esperada=0, fecha=fecha_futura, hora="11:00")).status_code == 200
    assert client.put(panel + "/reprogramar", headers=h, json=dict(version_esperada=1, fecha=fecha_futura, hora="12:00")).status_code == 200
    baja = dict(nombre="Luis", activo=False, servicio_ids=[n["combo"]] if retirar == "asignacion" else [n["corte"]])
    r = client.put(persona, headers=h, json=baja)
    assert len(r.json()["citas_en_conflicto"]) == 1
    assert client.get(publica).json()["estado"] == "activa"
    assert client.get(publica + "/horas_libres?fecha=" + fecha_futura).status_code == 409


def test_m02_dos_pantallas(client, negocio, fecha_futura, sql, dueno, crear_usuario):
    admin = crear_usuario(None, "admin")["headers"]
    publica, panel = reservar(client, negocio, fecha_futura, sql)
    h = dueno["headers"]
    v = client.get(publica).json()["version"]
    assert client.get("/panel/agenda?fecha=" + fecha_futura, headers=h).json()[0]["version"] == v
    mover = dict(fecha=fecha_futura, hora="12:00", version_esperada=v)
    assert client.post(publica + "/reprogramar", json=mover).status_code == 200
    mover["hora"] = "14:00"
    assert client.put(panel + "/reprogramar", json=mover, headers=h).status_code == 409
    assert client.post(publica + "/reprogramar", json=mover).status_code == 409
    assert client.get(publica).json()["hora_inicio"] == "12:00"
    ruta = f"/prestadores/{negocio['luis']}/horarios"
    semana = client.get("/panel" + ruta, headers=h).json()
    cambio = dict(rangos=semana[:-1], version_esperada=semana)
    assert client.put("/panel" + ruta, json=cambio, headers=h).status_code == 200
    cambio["rangos"] = []
    assert client.put(f"/admin/negocios/{negocio['id']}" + ruta, json=cambio, headers=admin).status_code == 409
    assert client.get("/panel" + ruta, headers=h).json() == semana[:-1]


def test_a11_corte_tras_commit(client, negocio, fecha_futura, sql, crear_negocio, monkeypatch):
    from routers import publico
    import secrets
    conectar = publico.conectar_bd

    class RespuestaPerdida:
        def __init__(self):
            self.db = conectar()

        def __getattr__(self, nombre):
            return getattr(self.db, nombre)

        def commit(self):
            self.db.commit()
            raise OSError("Se cortó la conexión después del commit")

    ruta = f"/publico/{negocio['slug']}"
    intento = dict(intento_id=secrets.token_hex(32))
    datos = {**datos_cita(negocio, fecha_futura), **intento}
    consulta = ruta + "/consultar-intento"
    with monkeypatch.context() as m:
        m.setattr(publico, "conectar_bd", RespuestaPerdida)
        assert client.post(ruta + "/agendar", json=datos).status_code == 500
    resultado = client.post(consulta, json=intento)
    assert resultado.status_code == 200 and resultado.json()["token"]
    assert client.post(f"/publico/{crear_negocio()['slug']}/consultar-intento", json=intento).status_code == 404
    assert client.post(ruta + "/agendar", json=datos).json() == resultado.json()
    assert client.post(ruta + "/agendar", json=dict(datos, hora="12:00")).status_code == 409
    assert len(sql("SELECT id FROM citas WHERE negocio_id=%s", (negocio["id"],))) == 1
    sql("UPDATE intentos_reserva SET vence_utc=UTC_TIMESTAMP() WHERE negocio_id=%s", (negocio["id"],))
    assert client.post(consulta, json=intento).status_code == 410
    assert client.post(ruta + "/agendar", json=datos).status_code == 410


@pytest.mark.parametrize("panel", [False, True])
@pytest.mark.parametrize("cambio", ["profesional", "raiz", "variante"])
def test_m24_renombrar_sin_cambiar_importes(client, negocio, dueno, sql, fecha_futura, monkeypatch, panel, cambio):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-pruebas-de-cotizacion-distinta-del-jwt")
    n = negocio
    variante = sql("INSERT INTO servicios (negocio_id,padre_id,nombre,precio,duracion_min) VALUES (%s,%s,'Largo',100,45)",
                   (n["id"], n["corte"]))
    base = "/panel" if panel else f"/publico/{n['slug']}"
    h = dueno["headers"] if panel else {}
    seleccion = dict(prestador_id=n["luis"], servicio_id=variante)
    def cotizar():
        return client.post(base + "/cotizar", headers=h, json=seleccion).json()
    anterior = cotizar()
    if cambio == "profesional":
        sql("UPDATE prestadores SET nombre='Nuevo' WHERE id=%s", (n["luis"],))
    else:
        sql("UPDATE servicios SET nombre='Nuevo' WHERE id=%s", (variante if cambio == "variante" else n["corte"],))
    datos = {**datos_cita(n, fecha_futura), **seleccion, "cotizacion_token": anterior["cotizacion_token"]}
    ruta = base + ("/citas" if panel else "/agendar")
    assert client.post(ruta, headers=h, json=datos).status_code == 409
    nueva = cotizar()
    assert nueva["precio"] == anterior["precio"] and nueva["duracion_min"] == anterior["duracion_min"]
    assert "Nuevo" in nueva["servicio"] + nueva["prestador"]
    datos["cotizacion_token"] = nueva["cotizacion_token"]
    assert client.post(ruta, headers=h, json=datos).status_code == 200


@pytest.mark.parametrize("minutos", [45, 90, 120])
def test_b04_duracion_historica_con_extra_hasta_medianoche(client, negocio, fecha_futura, sql, monkeypatch, minutos):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-de-pruebas-de-cotizacion-distinta-del-jwt")
    n = negocio
    sql("UPDATE horarios SET hora_fin='24:00:00' WHERE prestador_id=%s", (n["luis"],))
    extra = sql("INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min) "
                "VALUES (%s,%s,'Extra',10,%s)", (n["id"], n["corte"], minutos - 30))
    base = f"/publico/{n['slug']}"
    seleccion = dict(prestador_id=n["luis"], servicio_id=n["corte"], extras_ids=[extra])
    token = client.post(base + "/cotizar", json=seleccion).json()["cotizacion_token"]
    datos = dict(datos_cita(n, fecha_futura), cotizacion_token=token)
    cita = client.post(base + "/agendar", json=datos).json()
    assert cita["duracion_min"] == minutos
    sql("UPDATE servicio_extras SET duracion_min=5 WHERE id=%s", (extra,))
    ruta = "/cita/" + cita["token"]
    assert client.get(ruta).json()["duracion_min"] == minutos
    hora, minuto = divmod(1440 - minutos, 60)
    if minuto == 15:  # la cuadrícula de 30 minutos parte de la apertura
        sql("UPDATE horarios SET hora_inicio='09:15:00' WHERE prestador_id=%s", (n["luis"],))
    mover = dict(fecha=fecha_futura, hora=f"{hora:02}:{minuto:02}", version_esperada=cita["version"])
    movida = client.post(ruta + "/reprogramar", json=mover).json()
    assert movida["duracion_min"] == minutos and movida["hora_fin"] == "24:00"
