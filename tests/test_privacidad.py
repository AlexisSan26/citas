from datetime import timedelta
import json
from zipfile import ZipFile

import pytest
from conftest import _conexion_admin, TEST_SCHEMA
from disponibilidad import ahora_mx
from scripts.privacidad import tramitar
from suscripciones import sumar_meses
from test_bloque5 import reserva


def cita(client, sql, n, fecha, hora="10:00"):
    d = reserva(n, fecha, hora)
    r = client.post("/publico/" + n["slug"] + "/agendar", json=d)
    r.raise_for_status()
    return sql("SELECT id FROM citas WHERE token=%s", (r.json()["token"],), uno=True)["id"]


def test_m23_avisos_no_borran(client, negocio, crear_negocio, crear_usuario, sql, fecha_futura):
    h = crear_usuario(None, "admin")["headers"]
    hoy = ahora_mx().date()
    id_cita = cita(client, sql, negocio, fecha_futura)
    sql("UPDATE citas SET fecha=%s WHERE id=%s", (sumar_meses(hoy, -24), id_cita))
    pendientes = client.get("/admin/negocios", headers=h).json()["revisiones"]
    for plan in ("prueba", "pagado", "cortesia"):
        for dias in (89, 90, 91):
            otro = crear_negocio(vence_el=hoy - timedelta(days=dias))
            sql("UPDATE negocios SET plan=%s WHERE id=%s", (plan, otro["id"]))
            r = client.get("/admin/negocios", params=dict(buscar=otro["slug"], estado="revision"), headers=h)
            assert r.status_code == 200
            if dias >= 90:
                pendientes += 1
            assert r.json()["revisiones"] == pendientes
            assert any(n["id"] == otro["id"] and n["revisar_cuenta"] for n in r.json()["negocios"]) == (dias >= 90)
    r = client.get("/admin/negocios", params=dict(buscar=negocio["slug"], estado="revision"), headers=h)
    assert r.json()["revisiones"] >= 3
    assert any(n["revisar_historial"] for n in r.json()["negocios"] if n["id"] == negocio["id"])
    assert sql("SELECT id FROM citas WHERE id=%s", (id_cita,))


def test_m23_exportar_aprobar_y_aislar(client, negocio, dueno, crear_negocio, sql, fecha_futura, tmp_path):
    n = negocio["id"]
    uno = cita(client, sql, negocio, fecha_futura)
    dos = cita(client, sql, negocio, fecha_futura, "11:00")
    ajeno = cita(client, sql, crear_negocio(), fecha_futura)
    sql("UPDATE citas SET cliente_nombre='=prueba' WHERE id=%s", (uno,))
    sql("INSERT INTO cita_extras (negocio_id,cita_id,nombre,precio) VALUES (%s,%s,'Texto',20)", (n, uno))
    tmp_path.chmod(0o700)
    with _conexion_admin() as con:
        con.database = TEST_SCHEMA
        def ejecutar(folio="caso1", ids=(uno,), **opciones):
            return tramitar(con, tmp_path, folio, n, "cliente" if ids else "negocio", ids, **opciones)
        with pytest.raises(ValueError):
            ejecutar()
        with pytest.raises(ValueError):
            ejecutar(ids=(ajeno,), verificado=True)
        previo = ejecutar(verificado=True)
        with ZipFile(tmp_path / "caso1.zip") as z:
            assert "'=prueba" in z.read("citas.csv").decode()
            datos = json.loads(z.read("datos.json"))
            assert list(c["id"] for c in datos["citas"]) == [uno]
            assert "token" not in datos["citas"][0] and "usuarios" not in datos
        with pytest.raises(ValueError, match="activas"):
            ejecutar(verificado=True, aprobacion=previo["huella"], entregado=True)
        sql("UPDATE citas SET estado='cancelada' WHERE negocio_id=%s", (n,))
        with pytest.raises(ValueError, match="cambió"):
            ejecutar(verificado=True, aprobacion=previo["huella"], entregado=True)
        caso = ejecutar("caso2", verificado=True)
        with pytest.raises(ValueError, match="entrega"):
            ejecutar("caso2", verificado=True, aprobacion=caso["huella"])
        ejecutar("caso2", verificado=True, aprobacion=caso["huella"], entregado=True)
        assert not sql("SELECT id FROM citas WHERE id=%s", (uno,))
        assert sql("SELECT id FROM citas WHERE id=%s", (dos,))
        caso = ejecutar("caso3", (), verificado=True)
        with ZipFile(tmp_path / "caso3.zip") as z:
            assert b"password_hash" not in z.read("datos.json")
        with pytest.raises(ValueError, match="bloqueada"):
            ejecutar("caso3", (), verificado=True, aprobacion=caso["huella"], entregado=True)
        sql("UPDATE negocios SET activo=0 WHERE id=%s", (n,))
        ejecutar("caso3", (), verificado=True, aprobacion=caso["huella"], entregado=True)
        assert not sql("SELECT id FROM citas WHERE negocio_id=%s", (n,))
        assert not sql("SELECT id FROM usuarios WHERE negocio_id=%s", (n,))
        assert sql("SELECT id FROM citas WHERE id=%s", (ajeno,))
        assert json.loads((tmp_path / "caso3.jsonl").read_text().splitlines()[-1])["estado"] == "supresión confirmada"


def test_m23_historial_excluye_citas_recientes(client, negocio, fecha_futura, sql, tmp_path):
    viejo = cita(client, sql, negocio, fecha_futura)
    reciente = cita(client, sql, negocio, fecha_futura, "11:00")
    sql("UPDATE citas SET estado='completada',fecha=%s WHERE id=%s",
        (sumar_meses(ahora_mx().date(), -25), viejo))
    tmp_path.chmod(0o700)
    with _conexion_admin() as con:
        con.database = TEST_SCHEMA
        argumentos = (con, tmp_path, "hist1", negocio["id"], "historial")
        caso = tramitar(*argumentos, verificado=True)
        assert caso["citas"] == 1
        tramitar(*argumentos, verificado=True, aprobacion=caso["huella"], entregado=True)
        assert not sql("SELECT id FROM citas WHERE id=%s", (viejo,))
        assert sql("SELECT id FROM citas WHERE id=%s", (reciente,))


def test_m23_zip_imagenes_y_pausa_explicita(client, negocio, crear_negocio, sql, fecha_futura, tmp_path):
    n = negocio["id"]
    ajeno = crear_negocio()
    tmp_path.chmod(0o700)
    id_cita = cita(client, sql, negocio, fecha_futura)
    token = sql("SELECT token FROM citas WHERE id=%s", (id_cita,), uno=True)["token"]
    for negocio_id, contenido in [(n, b"propia"), (ajeno["id"], b"ajena")]:
        sql("INSERT INTO imagenes (negocio_id,tipo,mime,datos) VALUES (%s,'logo','image/png',%s)",
            (negocio_id, contenido))
    with _conexion_admin() as con:
        con.database = TEST_SCHEMA
        def preparar(folio, **kwargs):
            return tramitar(con, tmp_path, folio, n, "negocio", verificado=True, **kwargs)
        preparar("sololectura")
        with pytest.raises(ValueError):
            preparar("invalido", pausar=ajeno["slug"])
        assert client.get("/publico/" + negocio["slug"]).status_code == 200
        preparar("salida", pausar=negocio["slug"])
    with ZipFile(tmp_path / "salida.zip") as z:
        assert z.read("imagenes/logo.png") == b"propia"
        assert "no son CFDI" in z.read("LEEME.txt").decode()
        datos = json.loads(z.read("datos.json"))
        assert "color_principal" in datos["negocio"][0]
        assert token.encode() not in z.read("datos.json")
        assert len(datos["imagenes"]) == 1
    evento = json.loads((tmp_path / "salida.jsonl").read_text().splitlines()[0])
    assert "revisar_salida_utc" in evento
    assert client.get("/publico/" + negocio["slug"]).status_code == 404
    assert client.get("/publico/" + ajeno["slug"]).status_code == 200
    assert client.get("/cita/" + token).status_code == 200
    assert client.post("/cita/" + token + "/cancelar").status_code == 200


def test_m23_referencia_de_pago_solo_en_recibos_del_negocio(client, negocio, crear_negocio,
                                                           crear_usuario, sql, fecha_futura, tmp_path):
    import csv
    from test_bloque7 import _cobro

    admin = crear_usuario(None, "admin")["headers"]
    n = negocio["id"]
    id_cita = cita(client, sql, negocio, fecha_futura)
    for negocio_id, referencia in [(n, "pago-local-23"), (crear_negocio()["id"], "pago-ajeno-23")]:
        pago = _cobro(client, admin, negocio_id, referencia)
        client.post(f"/admin/negocios/{negocio_id}/cobros", headers=admin, json=pago).raise_for_status()
    recibo, = client.get(f"/admin/negocios/{n}/cobros", headers=admin).json()
    assert recibo["referencia"] == "PAGO-LOCAL-23"
    tmp_path.chmod(0o700)
    with _conexion_admin() as con:
        con.database = TEST_SCHEMA
        tramitar(con, tmp_path, "dueno", n, "negocio", verificado=True)
        tramitar(con, tmp_path, "cliente", n, "cliente", [id_cita], verificado=True)
    with ZipFile(tmp_path / "dueno.zip") as z:
        recibos = json.loads(z.read("datos.json"))["cobros"]
        filas = csv.DictReader(z.read("cobros.csv").decode("utf-8-sig").splitlines())
        for tabla in (recibos, filas):
            assert [fila["referencia"] for fila in tabla] == [recibo["referencia"]]
    with ZipFile(tmp_path / "cliente.zip") as z:
        assert "cobros.csv" not in z.namelist()
        assert "cobros" not in json.loads(z.read("datos.json"))
