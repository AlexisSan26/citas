"""
Tests de la Fase 2: horas libres, agendar, cancelar y reprogramar por token,
aislamiento entre negocios y reservas simultáneas (solo una gana).
"""
import threading
from datetime import date, timedelta
import pytest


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


@pytest.mark.parametrize("telefono", ["12345", "22811122334455", "sin numero"])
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
                           cliente_telefono, fecha, hora_inicio, hora_fin, token)
        VALUES (%s, %s, %s, 'Intento cruzado', '2281112233',
                DATE_ADD(CURDATE(), INTERVAL 2 DAY), '10:00', '10:30', %s)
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
    r = client.post(f"/cita/{token}/reprogramar", json={"fecha": fecha_futura, "hora": "14:00"})
    assert r.status_code == 200, r.text
    assert (r.json()["hora_inicio"], r.json()["token"]) == ("14:00", token)
    horas = _libres(client, negocio, fecha_futura)
    assert "10:00" in horas and "14:00" not in horas


def test_reprogramar_encima_de_su_propio_horario(client, negocio, fecha_futura):
    """Una cita de 60 min a las 10:00 se puede recorrer a las 10:30 (se traslapa consigo misma)."""
    token = _agendar(client, negocio, fecha_futura, "10:00", servicio=negocio["combo"]).json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"fecha": fecha_futura, "hora": "10:30"})
    assert r.status_code == 200, r.text
    assert r.json()["hora_fin"] == "11:30"


def test_reprogramar_a_hora_ocupada(client, negocio, fecha_futura):
    _agendar(client, negocio, fecha_futura, "18:00")
    token = _agendar(client, negocio, fecha_futura, "19:00").json()["token"]
    r = client.post(f"/cita/{token}/reprogramar", json={"fecha": fecha_futura, "hora": "18:00"})
    assert r.status_code == 409


def test_no_se_modifica_una_cita_que_ya_paso(client, negocio, sql):
    token = "a" * 31 + "1"
    ayer = (date.today() - timedelta(days=1)).isoformat()
    sql("""INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre, cliente_telefono,
                              fecha, hora_inicio, hora_fin, token)
           VALUES (%s, %s, %s, 'Pasado', '2281112233', %s, '10:00', '10:30', %s)""",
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
        assert _agendar(client, negocio, fecha_futura, "12:00", telefono="2285550000").status_code == 429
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
