from datetime import datetime, timedelta
from unittest.mock import Mock

import disponibilidad
from reglas_citas import intervalo_cita


def _cursor(bloqueos=(), horario=(9, 12)):
    cursor = Mock()
    cursor.fetchall.side_effect = [
        [{"hora_inicio": timedelta(hours=horario[0]), "hora_fin": timedelta(hours=horario[1])}],
        [],
        list(bloqueos),
    ]
    return cursor


def test_anticipacion_publica_respeta_segundos_y_conserva_margen_panel(monkeypatch):
    corte = datetime(2030, 1, 2, 9, 0)
    monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: corte)
    fecha = corte.date()
    assert disponibilidad.horas_libres(_cursor(), 1, fecha, 30)[0] == "09:30"
    corte += timedelta(microseconds=1)
    assert disponibilidad.horas_libres(_cursor(), 1, fecha, 30)[0] == "10:00"
    assert disponibilidad.horas_libres(_cursor(), 1, fecha, 30, antelacion_min=-29)[0] == "09:00"


def test_bloqueo_con_segundos_ocupa_hasta_su_fin_exacto(monkeypatch):
    corte = datetime(2030, 1, 2, 8)
    monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: corte)
    bloqueos = [{"inicio": corte + timedelta(hours=1, minutes=45),
                 "fin": corte + timedelta(hours=2, seconds=1)}]
    ocupadas = []
    horas = disponibilidad.horas_libres(_cursor(bloqueos), 1, corte.date(), 30, ocupadas=ocupadas)
    assert horas == ["09:00", "10:30", "11:00", "11:30"]
    assert ocupadas == ["09:30", "10:00"]


def test_ultimo_turno_puede_terminar_a_medianoche(monkeypatch):
    ahora = datetime(2030, 1, 2, 8)
    monkeypatch.setattr(disponibilidad, "ahora_mx", lambda: ahora)
    assert disponibilidad.horas_libres(_cursor(horario=(23, 24)), 1, ahora.date(), 30) == ["23:00", "23:30"]
    assert intervalo_cita("23:30", 30) == (timedelta(hours=23, minutes=30), timedelta(days=1))
