"""M09. Todos los relojes salvo la vigencia comercial siguen al negocio."""
from datetime import datetime, timedelta
import json
from pathlib import Path

import pytest

import disponibilidad
from test_disponibilidad import _cursor
from zonas import CENTRO, ZONAS, local, revisar


FRONTERA = ["America/" + ciudad for ciudad in ("Tijuana", "Ciudad_Juarez", "Ojinaga", "Matamoros")]


@pytest.mark.parametrize("zona", ZONAS)
def test_m09_medianoche_anuario_y_ventana(zona, monkeypatch):
    invierno = {"Cancun": -5, "Hermosillo": -7, "Mazatlan": -7, "Tijuana": -8, "Ciudad_Juarez": -7}
    base = invierno.get(zona.split("/")[1], -6)
    for mes in (1, 7):
        desplazamiento = base + (mes == 7 and zona in FRONTERA)
        medianoche = datetime(2030, mes, 10)
        reloj = medianoche - timedelta(hours=6 + desplazamiento)
        assert local(reloj, zona) == medianoche
        monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: reloj - timedelta(minutes=10))
        libres = disponibilidad.horas_libres(_cursor(horario=(0, 2)), 1, medianoche.date(), 30, zona=zona)
        assert libres == ["00:30", "01:00", "01:30"]
        limite = medianoche.date() + timedelta(days=29)
        assert not disponibilidad.horas_libres(_cursor(), 1, limite, 30, zona=zona)
        monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: reloj)
        assert disponibilidad.horas_libres(_cursor(), 1, limite, 30, zona=zona)


@pytest.mark.parametrize("zona", FRONTERA)
def test_m09_cambios_fronterizos(zona, monkeypatch):
    for fecha, excluidas in [(datetime(2030, 3, 10), ["01:30", "02:00", "02:30"]),
                             (datetime(2030, 11, 3), ["00:30", "01:00", "01:30"])]:
        monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: fecha - timedelta(days=1))
        def horas(nombre, minutos=30):
            return disponibilidad.horas_libres(_cursor(horario=(0, 5)), 1, fecha.date(), minutos, zona=nombre)
        assert set(excluidas).isdisjoint(horas(zona))
        assert "03:00" in horas(zona) and "00:00" not in horas(zona, 210)
        assert set(excluidas).issubset(horas(CENTRO))
        assert revisar(dict(fecha=fecha.date(), hora_inicio=timedelta(minutes=30),
                            hora_fin=timedelta(hours=4)), zona)
    # A las 01:45 de Tijuana faltan 15 minutos reales para las 03:00.
    if zona.endswith("Tijuana"):
        monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: datetime(2030, 3, 10, 3, 45))
        assert disponibilidad.horas_libres(_cursor(horario=(0, 5)), 1, datetime(2030, 3, 10).date(),
                                          30, zona=zona)[0] == "03:30"


def test_m09_catalogo_y_publicacion(client, superadmin_zona, sql):
    from test_admin import _alta
    js = (Path(__file__).parents[1] / "web/js/zonas.js").read_text()
    assert json.loads(js.split("const ZONAS_MX = ")[1].split(";")[0]) == ZONAS
    for nombre in ["Europe/Madrid", "America/Denver", "UTC", "America/Phoenix"]:
        assert client.post("/admin/negocios", headers=superadmin_zona, json=_alta(zona_horaria=nombre)).status_code == 422
    n = client.post("/admin/negocios", headers=superadmin_zona, json=_alta(zona_horaria=FRONTERA[0])).json()
    assert sql("SELECT zona_horaria FROM negocios WHERE id=%s", (n["id"],), uno=True)["zona_horaria"] == FRONTERA[0]


@pytest.fixture
def superadmin_zona(client, crear_usuario):
    return crear_usuario(None, "admin")["headers"]


def test_m09_confirmacion_vinculada_a_las_citas(client, dueno, negocio, fecha_futura, sql):
    from test_bloque5 import reserva
    ruta = "/publico/" + negocio["slug"]
    h = dueno["headers"]
    assert client.get(ruta).json()["zona_horaria"] == CENTRO
    pago = client.get("/yo", headers=h).json()["suscripcion"]
    def cambiar(zona, firma=None):
        return client.put("/panel/zona", headers=h, json={"zona_horaria": zona, "confirmar": firma})
    assert cambiar("America/Hermosillo").status_code == 200
    token = client.post(ruta + "/agendar", json=reserva(negocio, fecha_futura)).json()["token"]
    previo = cambiar("America/Cancun")
    assert previo.status_code == 409 and previo.json()["detail"]["cantidad"] == 1
    assert client.post(ruta + "/agendar", json=reserva(negocio, fecha_futura, "11:00")).status_code == 200
    vigente = cambiar("America/Cancun", previo.json()["detail"]["confirmar"])
    assert vigente.status_code == 409 and vigente.json()["detail"]["cantidad"] == 2
    assert cambiar("America/Cancun", vigente.json()["detail"]["confirmar"]).status_code == 200
    cita = client.get("/cita/" + token).json()
    assert (cita["fecha"], cita["hora_inicio"], cita["zona_horaria"]) == (fecha_futura, "10:00", "America/Cancun")
    assert client.get("/yo", headers=h).json()["suscripcion"] == pago
    assert sql("SELECT COUNT(*) n FROM movimientos_cita WHERE negocio_id=%s", (negocio["id"],), uno=True)["n"] == 0


def test_m09_alta_google_y_confirmacion(client, monkeypatch):
    from test_registro import _registrar
    zona = "America/Cancun"
    r = _registrar(client, monkeypatch, email="prueba-zona-m09@gmail.com", slug="zonah", whatsapp="2282226699", zona_horaria=zona)
    assert r.status_code == 200, r.text
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    datos = dict(precios=True, horarios=True, equipo=True, contacto=True)
    assert client.put("/panel/publicar", headers=h, json=datos).status_code == 422
    assert client.put("/panel/publicar", headers=h, json=dict(datos, zona_horaria=CENTRO)).status_code == 409
    assert client.put("/panel/publicar", headers=h, json=dict(datos, zona_horaria=zona)).status_code == 200
    assert client.get("/publico/zonah").json()["zona_horaria"] == zona


def test_m09_hora_guardada_en_hueco_se_conserva_y_avisa(client, dueno, negocio, fecha_futura, sql):
    from test_bloque5 import reserva
    token = client.post("/publico/" + negocio["slug"] + "/agendar", json=reserva(negocio, fecha_futura)).json()["token"]
    sql("UPDATE citas SET fecha='2030-03-10', hora_inicio='02:00', hora_fin='02:30' WHERE negocio_id=%s",
        (negocio["id"],))
    datos = {"zona_horaria": "America/Tijuana"}
    h = dueno["headers"]
    aviso = client.put("/panel/zona", headers=h, json=datos).json()["detail"]
    assert aviso["revisar"] == ["2030-03-10 02:00"]
    datos["confirmar"] = aviso["confirmar"]
    assert client.put("/panel/zona", headers=h, json=datos).status_code == 200
    panel = client.get("/panel/agenda?fecha=2030-03-10", headers=h).json()[0]
    assert panel["inicio_utc"] is None
    for cita in (panel, client.get("/cita/" + token).json()):
        assert cita["revisar_zona"] and cita["hora_inicio"] == "02:00"


def test_m09_aviso_y_limite_a_medianoche(monkeypatch):
    from unittest.mock import Mock
    import push
    from routers import publico
    reloj = datetime(2030, 1, 5, 0, 15)
    monkeypatch.setattr(push, "ahora_mx", lambda: reloj)
    monkeypatch.setattr(publico, "ahora_mx", lambda: reloj)
    cursor = Mock()
    cursor.fetchone.return_value = {"total": 0}
    assert push._cuando(reloj.date(), timedelta(hours=10), "America/Tijuana").startswith("mañana")
    assert push._cuando(reloj.date(), timedelta(hours=10), "America/Cancun").startswith("hoy")
    publico._validar_limite_cliente(cursor, 1, "prueba", "America/Tijuana")
    ayer = reloj - timedelta(hours=2)
    assert cursor.execute.call_args.args[1][2:] == (ayer.date(), ayer.date(), ayer.time())
