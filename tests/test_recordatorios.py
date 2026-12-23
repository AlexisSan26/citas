from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from models import TokenData


@pytest.fixture
def panel_recordatorios(app, monkeypatch):
    from auth import get_current_user
    from routers import panel

    conexion = Mock()
    monkeypatch.setitem(app.dependency_overrides, get_current_user,
                        lambda: TokenData(id_negocio=2, id_usuario=4, rol="dueno", token_version=0))
    monkeypatch.setattr(panel, "conectar_bd", lambda: conexion)
    ahora = datetime(2031, 4, 3, 13, 0)
    monkeypatch.setattr("reglas_citas.ahora_mx", lambda: ahora)
    monkeypatch.setattr(panel, "ahora_mx", lambda: ahora)
    return conexion, ahora


@pytest.mark.parametrize("estado, hora_db, telefono, hora_vista, esperado", [
    ("activa", 14, "2281112233", "14:00", 200),
    ("activa", 15, "2281112233", "14:00", 409),
    ("activa", 13, "2281112233", "13:00", 409),
    ("cancelada", 14, "2281112233", "14:00", 409),
    ("activa", 14, "", "14:00", 409),
])
def test_marcar_recordatorio_verifica_el_horario_bajo_bloqueo(
        client, panel_recordatorios, estado, hora_db, telefono, hora_vista, esperado):
    conexion, ahora = panel_recordatorios
    cursor = conexion.cursor.return_value
    cursor.fetchone.return_value = dict(fecha=ahora.date(), hora_inicio=timedelta(hours=hora_db),
                                       estado=estado, cliente_telefono=telefono)
    r = client.put("/panel/recordatorios/9/enviado", json={"fecha": ahora.date().isoformat(), "hora": hora_vista})
    assert r.status_code == esperado
    consulta, params = cursor.execute.call_args_list[0].args
    assert "FOR UPDATE" in consulta and params == (9, 2)
    if esperado == 200:
        conexion.commit.assert_called_once()
        assert cursor.execute.call_count == 2
    else:
        conexion.commit.assert_not_called()
        assert cursor.execute.call_count == 1


def test_recordatorios_excluye_citas_que_ya_empezaron(client, panel_recordatorios):
    conexion, ahora = panel_recordatorios
    cursor = conexion.cursor.return_value
    cursor.fetchone.return_value = {"nombre": "Tienda", "slug": "tienda"}
    cursor.fetchall.return_value = []
    assert client.get("/panel/recordatorios?fecha=2031-04-02").json() == []
    cursor.execute.assert_not_called()
    assert client.get("/panel/recordatorios?fecha=2031-04-03").json() == []
    consulta, params = cursor.execute.call_args.args
    assert "c.hora_inicio > %s" in consulta and params == (2, ahora.date(), ahora.time())
    assert client.get("/panel/recordatorios?fecha=2031-04-04").json() == []
    consulta, params = cursor.execute.call_args.args
    assert "c.hora_inicio > %s" not in consulta and params[0] == 2
