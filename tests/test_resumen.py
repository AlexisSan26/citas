"""El resumen usa el calendario y el historial del negocio autenticado."""
from datetime import date, datetime
from uuid import uuid4


def insertar(sql, negocio, fecha, estado="completada", precio="150.00", *, persona="luis",
             servicio=None, nombre=None, hora="10:00"):
    return sql("""INSERT INTO citas (negocio_id, prestador_id, servicio_id, fecha, hora_inicio,
                  hora_fin, estado, precio, servicio_nombre, token, cliente_nombre, cliente_telefono)
                  VALUES (%s,%s,%s,%s,%s,'23:45',%s,%s,%s,%s,'Cliente privado','2281112233')""",
               (negocio["id"], negocio[persona], servicio or negocio["corte"], fecha, hora, estado,
                precio, nombre, uuid4().hex))


def resumen(client, dueno, periodo="hoy", **params):
    r = client.get("/panel/resumen", params=dict(periodo=periodo, **params), headers=dueno["headers"])
    r.raise_for_status()
    assert "no-store" in r.headers["cache-control"]
    assert "Cliente privado" not in r.text and "2281112233" not in r.text
    return r.json()


def test_resumen_privado_y_aislado(client, negocio, dueno, crear_negocio, crear_usuario, sql, monkeypatch):
    assert client.get("/panel/resumen").status_code == 401
    for rol in ("admin", "prestador"):
        u = crear_usuario(None if rol == "admin" else negocio["id"], rol)
        assert client.get("/panel/resumen", headers=u["headers"]).status_code == 403
    assert client.get("/panel/resumen?periodo=anual", headers=dueno["headers"]).status_code == 422
    monkeypatch.setattr("routers.panel.ahora_mx", lambda: datetime(2031, 2, 1, 12))
    otro = crear_negocio()
    insertar(sql, otro, "2031-02-01", precio=999, nombre="Otro negocio")
    insertar(sql, otro, "2031-02-01", "activa")
    h = crear_usuario(otro["id"])
    assert resumen(client, h)["ventas"] == 999
    for periodo in ("hoy", "semana", "mes"):
        datos = resumen(client, dueno, periodo, negocio_id=otro["id"])
        assert datos["ventas"] == datos["servicios"] == 0
        assert not datos["mas_pedidos"] and "Otro negocio" not in str(datos)
        assert all(p["ventas"] == 0 for p in datos["profesionales"])
        if periodo == "hoy":
            assert datos["por_cobrar"] == {"cantidad": 0, "importe": 0}


def test_resumen_calendario_local(client, negocio, dueno, sql, monkeypatch):
    # Lunes en el centro, domingo y mes anterior en Tijuana.
    sql("UPDATE negocios SET zona_horaria='America/Tijuana' WHERE id=%s", (negocio["id"],))
    monkeypatch.setattr("routers.panel.ahora_mx", lambda: datetime(2032, 3, 1, 0, 30))
    for fecha, precio in [("2032-01-31", 500), ("2032-02-01", 10), ("2032-02-22", 20),
                          ("2032-02-23", 30), ("2032-02-29", 40), ("2032-03-01", 80)]:
        insertar(sql, negocio, fecha, precio=precio)
    for periodo, desde, ventas in [("hoy", "2032-02-29", 40), ("semana", "2032-02-23", 70),
                                    ("mes", "2032-02-01", 100)]:
        datos = resumen(client, dueno, periodo)
        assert (datos["desde"], datos["hasta"], datos["ventas"]) == (desde, "2032-02-29", ventas)
        assert ("por_cobrar" in datos) == (periodo == "hoy")
    monkeypatch.setattr("routers.panel.ahora_mx", lambda: datetime(2032, 3, 1, 2))
    datos = resumen(client, dueno, "semana")
    assert (datos["desde"], datos["hasta"], datos["ventas"]) == ("2032-03-01", "2032-03-07", 80)


def test_resumen_ventas_historicas_y_equipo(client, negocio, dueno, sql, monkeypatch):
    dia = date(2030, 12, 31)
    monkeypatch.setattr("routers.panel.ahora_mx", lambda: datetime(2030, 12, 31, 12))
    n = negocio["id"]
    variante = sql("""INSERT INTO servicios (negocio_id,padre_id,nombre,precio,duracion_min)
                      VALUES (%s,%s,'Fade',190,30)""", (n, negocio["corte"]))
    cita = insertar(sql, negocio, dia, precio="235.15", servicio=variante, nombre="Fade")
    for extra in ("Lavado", "Diseño"):
        sql("INSERT INTO cita_extras (negocio_id,cita_id,nombre,precio) VALUES (%s,%s,%s,20)", (n, cita, extra))
    insertar(sql, negocio, dia, precio="190.10", servicio=variante, nombre="Fade")
    insertar(sql, negocio, dia, precio="100.05", persona="mario")
    insertar(sql, negocio, dia, "cancelada", 800)
    insertar(sql, negocio, dia, "no_llego", 900)
    insertar(sql, negocio, dia, "activa", 99)
    insertar(sql, negocio, dia, "activa", "75.50", hora="17:00")
    sql("UPDATE servicios SET precio=500, nombre='Actual' WHERE id=%s", (variante,))
    semana = resumen(client, dueno, "semana")
    assert (semana["desde"], semana["hasta"]) == ("2030-12-30", "2031-01-05")
    d = resumen(client, dueno)
    assert d["ventas"] == 525.30 and d["servicios"] == 3
    assert d["cancelaciones"] == d["no_llegaron"] == 1
    assert d["por_cobrar"] == {"cantidad": 2, "importe": 174.50}
    assert d["tipo"] == "barberia"
    assert d["profesionales"] == [
        {"nombre": "Luis", "servicios": 2, "ventas": 425.25},
        {"nombre": "Mario", "servicios": 1, "ventas": 100.05}]
    assert d["mas_pedidos"] == [{"nombre": "Corte · Fade", "cantidad": 2}, {"nombre": "Corte", "cantidad": 1}]
    for nombre in ("Barba", "Diseño", "Lavado"):
        sid = sql("INSERT INTO servicios (negocio_id,nombre,precio,duracion_min) VALUES (%s,%s,20,30)", (n, nombre))
        insertar(sql, negocio, dia, servicio=sid)
    assert [s["nombre"] for s in resumen(client, dueno)["mas_pedidos"]] == ["Corte · Fade", "Barba", "Corte"]


def test_resumen_equipo_individual_e_historico(client, negocio, dueno, sql, monkeypatch):
    monkeypatch.setattr("routers.panel.ahora_mx", lambda: datetime(2030, 1, 15, 12))
    insertar(sql, negocio, "2030-01-10", persona="mario")
    sql("UPDATE prestadores SET activo=0 WHERE id=%s", (negocio["mario"],))
    assert resumen(client, dueno)["profesionales"] == []
    d = resumen(client, dueno, "mes")
    assert d["profesionales"] == [
        {"nombre": "Mario", "servicios": 1, "ventas": 150},
        {"nombre": "Luis", "servicios": 0, "ventas": 0}]
