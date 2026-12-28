from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from zonas import CENTRO, local, instante, intervalo_valido

PASO_MIN = 30             # cada cuántos minutos puede empezar una cita
ANTELACION_MIN = 30       # no se puede agendar con menos de 30 min de anticipación
# Último día incluido para reservar y mover, contado a partir de hoy en el negocio.
DIAS_CLIENTE = 29
DIAS_PANEL = 60
TZ_MX = ZoneInfo(CENTRO)


def ahora_mx() -> datetime:
    return datetime.now(TZ_MX).replace(tzinfo=None)


def horas_libres(cursor, prestador_id: int, fecha: date, duracion_min: int,
                 excluir_cita_id: int | None = None,
                 antelacion_min: int = ANTELACION_MIN,
                 ocupadas: list[str] | None = None, *,
                 max_dias: int = DIAS_CLIENTE, zona: str = CENTRO) -> list[str]:
    """Horas de inicio disponibles ('HH:MM') para un prestador en una fecha.

    horario del día - bloqueos - citas activas. El cursor debe ser dictionary=True.
    excluir_cita_id: al reprogramar, la cita que se mueve no se cuenta como ocupada.
    """
    ahora = ahora_mx()
    hoy = local(ahora, zona).date()
    if fecha < hoy or fecha > hoy + timedelta(days=max_dias):
        return []

    cursor.execute(
        "SELECT hora_inicio, hora_fin FROM horarios WHERE prestador_id = %s AND dia_semana = %s",
        (prestador_id, fecha.weekday())
    )
    rangos = sorted((r['hora_inicio'], r['hora_fin']) for r in cursor.fetchall())
    if not rangos:
        return []  # día de descanso

    ocupado = []  # intervalos relativos a la medianoche

    cursor.execute(
        "SELECT hora_inicio, hora_fin FROM citas "
        "WHERE prestador_id = %s AND fecha = %s AND estado = 'activa' AND id <> %s",
        (prestador_id, fecha, excluir_cita_id or 0)
    )
    for c in cursor.fetchall():
        ocupado.append((c['hora_inicio'], c['hora_fin']))

    # Solo los finales de citas activas en :15 o :45, nunca los de bloqueos.
    cuarto = timedelta(minutes=15)
    finales = {fin for _, fin in ocupado if fin % timedelta(minutes=30) == cuarto}

    inicio_dia = datetime.combine(fecha, time.min)
    fin_dia = inicio_dia + timedelta(days=1)
    cursor.execute(
        "SELECT inicio, fin FROM bloqueos WHERE prestador_id = %s AND inicio < %s AND fin > %s",
        (prestador_id, fin_dia, inicio_dia)
    )
    for b in cursor.fetchall():
        ini = max(b['inicio'], inicio_dia)
        fin = min(b['fin'], fin_dia)
        ocupado.append((ini - inicio_dia, fin - inicio_dia))

    # El panel conserva el margen para anotar el turno que acaba de empezar.
    if antelacion_min < 0:
        ahora = ahora.replace(second=0, microsecond=0)
    minimo = instante(ahora, CENTRO) + timedelta(minutes=antelacion_min)
    duracion = timedelta(minutes=duracion_min)
    paso = timedelta(minutes=PASO_MIN)
    minuto = timedelta(minutes=1)
    libres = []
    for ini_rango, fin_rango in rangos:
        # Los inicios enviados por la API tienen precisión de minutos.
        t = -(-ini_rango // minuto) * minuto
        inicios = {fin for fin in finales if t <= fin and fin + duracion <= fin_rango}
        while t + duracion <= fin_rango:
            inicios.add(t)
            t += paso
        for t in sorted(inicios):
            fin = t + duracion
            if (intervalo_valido(inicio_dia + t, inicio_dia + fin, zona)
                    and instante(inicio_dia + t, zona) >= minimo):
                minutos = t // minuto
                hora = f"{minutos // 60:02d}:{minutos % 60:02d}"
                if all(fin <= o_ini or t >= o_fin for o_ini, o_fin in ocupado):
                    libres.append(hora)
                elif ocupadas is not None and t not in finales:
                    ocupadas.append(hora)
    return libres
