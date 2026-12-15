from datetime import date, datetime, time, timedelta, timezone

PASO_MIN = 30             # cada cuántos minutos puede empezar una cita
ANTELACION_MIN = 30       # no se puede agendar con menos de 30 min de anticipación
MAX_DIAS_ADELANTE = 60    # hasta cuántos días en el futuro se puede agendar
TZ_MX = timezone(timedelta(hours=-6))


def ahora_mx() -> datetime:
    return datetime.now(TZ_MX).replace(tzinfo=None)


def _minutos(td: timedelta) -> int:
    return int(td.total_seconds() // 60)


def horas_libres(cursor, prestador_id: int, fecha: date, duracion_min: int,
                 excluir_cita_id: int | None = None,
                 antelacion_min: int = ANTELACION_MIN,
                 ocupadas: list[str] | None = None) -> list[str]:
    """Horas de inicio disponibles ('HH:MM') para un prestador en una fecha.

    horario del día - bloqueos - citas activas. El cursor debe ser dictionary=True.
    excluir_cita_id: al reprogramar, la cita que se mueve no se cuenta como ocupada.
    """
    ahora = ahora_mx()
    hoy = ahora.date()
    if fecha < hoy or fecha > hoy + timedelta(days=MAX_DIAS_ADELANTE):
        return []

    cursor.execute(
        "SELECT hora_inicio, hora_fin FROM horarios WHERE prestador_id = %s AND dia_semana = %s",
        (prestador_id, fecha.weekday())
    )
    rangos = [(_minutos(r['hora_inicio']), _minutos(r['hora_fin'])) for r in cursor.fetchall()]
    if not rangos:
        return []  # día de descanso

    ocupado = []  # intervalos (inicio_min, fin_min) del día

    cursor.execute(
        "SELECT hora_inicio, hora_fin FROM citas "
        "WHERE prestador_id = %s AND fecha = %s AND estado = 'activa' AND id <> %s",
        (prestador_id, fecha, excluir_cita_id or 0)
    )
    for c in cursor.fetchall():
        ocupado.append((_minutos(c['hora_inicio']), _minutos(c['hora_fin'])))

    inicio_dia = datetime.combine(fecha, time.min)
    fin_dia = inicio_dia + timedelta(days=1)
    cursor.execute(
        "SELECT inicio, fin FROM bloqueos WHERE prestador_id = %s AND inicio < %s AND fin > %s",
        (prestador_id, fin_dia, inicio_dia)
    )
    for b in cursor.fetchall():
        ini = max(b['inicio'], inicio_dia)
        fin = min(b['fin'], fin_dia)
        ocupado.append((_minutos(ini - inicio_dia), _minutos(fin - inicio_dia)))

    minimo = ahora.hour * 60 + ahora.minute + antelacion_min if fecha == hoy else None

    libres = []
    for ini_rango, fin_rango in rangos:
        t = ini_rango
        while t + duracion_min <= fin_rango:
            sin_choque = all(t + duracion_min <= o_ini or t >= o_fin for o_ini, o_fin in ocupado)
            if minimo is None or t >= minimo:
                hora = f"{t // 60:02d}:{t % 60:02d}"
                if sin_choque:
                    libres.append(hora)
                elif ocupadas is not None:
                    ocupadas.append(hora)   # para mostrarla tachada en la página
            t += PASO_MIN
    return libres