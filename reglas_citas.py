"""Reglas compartidas de citas, duración y selección de servicios."""

import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException

from cotizaciones import CotizacionInvalida, leer_cotizacion
from disponibilidad import ahora_mx
from zonas import CENTRO, local

NO_DISPONIBLE = "Esa hora ya no está disponible. Elige otra."


def hhmm(td: timedelta) -> str:
    minutos = int(td.total_seconds() // 60)
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def intervalo_cita(hora: str, duracion_min: int) -> tuple[timedelta, timedelta]:
    """Valores TIME de MySQL relativos al día de la cita, incluido un fin a las 24:00."""
    horas, minutos = map(int, hora.split(":"))
    inicio = timedelta(hours=horas, minutes=minutos)
    return inicio, inicio + timedelta(minutes=duracion_min)


def duracion_cita(cita: dict) -> int:
    """Minutos con los que se agendó: al mover la cita no cambia aunque el servicio haya cambiado."""
    return int((cita['hora_fin'] - cita['hora_inicio']).total_seconds() // 60)


def registrar_movimiento(cursor, negocio_id, cita_id, cita, datos, origen):
    cursor.execute("""
        INSERT INTO movimientos_cita (negocio_id, cita_id, fecha_anterior, hora_anterior,
                                       fecha_nueva, hora_nueva, origen)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """, (negocio_id, cita_id, cita["fecha"], cita["hora_inicio"], datos.fecha, datos.hora, origen))


def ya_empezo(cita: dict, zona: str = CENTRO) -> bool:
    return datetime.combine(cita['fecha'], datetime.min.time()) + cita['hora_inicio'] <= local(ahora_mx(), zona)


def _servicio_disponible(cursor, id_negocio: int, prestador_id: int, servicio_id: int,
                         bloquear: bool = False) -> dict:
    # EXISTS conserva una sola fila si el prestador tiene asignadas la variante y su raíz.
    sql = """
        SELECT s.id, s.padre_id, s.precio, s.duracion_min, s.nombre AS servicio_nombre, p.nombre AS prestador_nombre,
               (SELECT sp.nombre FROM servicios sp WHERE sp.id=s.padre_id AND sp.negocio_id=s.negocio_id) AS raiz_nombre
        FROM prestadores p
        JOIN servicios s ON s.id = %s AND s.negocio_id = p.negocio_id
        WHERE p.id = %s
          AND p.negocio_id = %s
          AND p.activo = 1 AND s.activo = 1
          AND EXISTS (
              SELECT 1 FROM prestador_servicios ps
              WHERE ps.prestador_id = p.id AND ps.negocio_id = p.negocio_id
                AND ps.servicio_id IN (s.id, COALESCE(s.padre_id, s.id))
          )
          AND (s.padre_id IS NULL OR EXISTS (
              SELECT 1 FROM servicios sp
              WHERE sp.id = s.padre_id AND sp.negocio_id = s.negocio_id AND sp.activo = 1
          ))
    """
    if bloquear:
        sql += " FOR UPDATE OF p"
    cursor.execute(sql, (servicio_id, prestador_id, id_negocio))
    fila = cursor.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador",
                            headers={"X-Codigo-Reserva": "SERVICIO_NO_DISPONIBLE"})
    return fila


def validar_prestador_historico(cursor, id_negocio, prestador_id, bloquear=False):
    """Las citas existentes conservan la asignación y duración contratadas."""
    sql = "SELECT id FROM prestadores WHERE negocio_id=%s AND id=%s AND activo=1"
    cursor.execute(sql + (" FOR UPDATE" if bloquear else ""), (id_negocio, prestador_id))
    if not cursor.fetchone():
        raise HTTPException(409, "El profesional ya no está disponible. Contacta al negocio.")


def detalle_paquete(cursor, id_negocio: int, prestador_id: int, servicio_id: int,
                    extras_ids: list[int] | None = None, bloquear: bool = False) -> dict:
    """Valida servicio/variante y extras del mismo negocio; calcula precio y duración en servidor."""
    extras_ids = sorted(set(extras_ids or []))
    if bloquear:
        # Orden global de candados: prestador -> familia de servicios -> extras.
        cursor.execute(
            "SELECT id FROM prestadores WHERE id = %s AND negocio_id = %s FOR UPDATE",
            (prestador_id, id_negocio)
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador",
                            headers={"X-Codigo-Reserva": "SERVICIO_NO_DISPONIBLE"})
        cursor.execute(
            "SELECT padre_id FROM servicios WHERE id = %s AND negocio_id = %s",
            (servicio_id, id_negocio)
        )
        fila_servicio = cursor.fetchone()
        if not fila_servicio:
            raise HTTPException(status_code=404, detail="Ese servicio no está disponible con ese prestador",
                            headers={"X-Codigo-Reserva": "SERVICIO_NO_DISPONIBLE"})
        raiz_id_bloqueo = int(fila_servicio["padre_id"] or servicio_id)
        cursor.execute(
            "SELECT id FROM servicios WHERE negocio_id = %s AND (id = %s OR padre_id = %s) "
            "ORDER BY id FOR UPDATE",
            (id_negocio, raiz_id_bloqueo, raiz_id_bloqueo)
        )
        cursor.fetchall()

    servicio = _servicio_disponible(cursor, id_negocio, prestador_id, servicio_id)
    raiz_id = int(servicio["padre_id"] or servicio["id"])
    if servicio["padre_id"] is None:
        cursor.execute("SELECT 1 FROM servicios WHERE negocio_id = %s AND padre_id = %s AND activo = 1 LIMIT 1",
                       (id_negocio, servicio_id))
        if cursor.fetchone():
            raise HTTPException(status_code=422, detail="Elige una variante de este servicio")

    extras = []
    if extras_ids:
        placeholders = ",".join(["%s"] * len(extras_ids))
        cursor.execute(
            f"SELECT id, nombre, precio, duracion_min FROM servicio_extras "
            f"WHERE negocio_id = %s AND servicio_id = %s AND activo = 1 AND id IN ({placeholders}) "
            "ORDER BY id",
            [id_negocio, raiz_id, *extras_ids]
        )
        extras = cursor.fetchall()
        if len(extras) != len(extras_ids):
            raise HTTPException(status_code=422, detail="Uno o más extras ya no están disponibles",
                                headers={"X-Codigo-Reserva": "EXTRAS_NO_DISPONIBLES"})

    precio_base = Decimal(str(servicio["precio"]))
    duracion_base = int(servicio["duracion_min"])
    precio_total = precio_base + sum((Decimal(str(e["precio"])) for e in extras), Decimal("0"))
    duracion_total = duracion_base + sum(int(e["duracion_min"]) for e in extras)
    if duracion_total > 960:
        raise HTTPException(status_code=422, detail="La duración total supera el máximo permitido")
    paquete = {
        "servicio_id": int(servicio["id"]),
        "raiz_id": raiz_id,
        "raiz_nombre": servicio["raiz_nombre"],
        "servicio_nombre": servicio["servicio_nombre"],
        "prestador_nombre": servicio["prestador_nombre"],
        "precio_base": f"{precio_base:.2f}",
        "duracion_base": duracion_base,
        "precio_total": f"{precio_total:.2f}",
        "duracion_min": duracion_total,
        "extras": [{"id": int(e["id"]), "nombre": e["nombre"],
                    "precio": f"{Decimal(str(e['precio'])):.2f}",
                    "duracion_min": int(e["duracion_min"])} for e in extras],
    }
    return paquete


def resumen_cotizacion(paquete: dict) -> dict:
    """La firma cubre la selección completa sin transportar las descripciones en la URL."""
    campos = ("servicio_id", "raiz_id", "precio_base", "duracion_base", "precio_total", "duracion_min")
    resumen = {campo: paquete[campo] for campo in campos}
    catalogo = json.dumps(paquete, ensure_ascii=False,
                          sort_keys=True, separators=(",", ":")).encode("utf-8")
    resumen["version_catalogo"] = hashlib.sha256(catalogo).hexdigest()
    resumen["extras_ids"] = [extra["id"] for extra in paquete["extras"]]
    return resumen


def paquete_con_cotizacion(cursor, negocio_id: int, prestador_id: int, servicio_id: int | None,
                           token: str, bloquear: bool = False) -> dict:
    """Revalida la cotización con el catálogo para consultar horarios o reservar."""
    try:
        cotizacion = leer_cotizacion(token)
    except CotizacionInvalida as exc:
        raise HTTPException(status_code=422, detail="La cotización no es válida o ya venció") from exc

    servicio_cotizado = cotizacion.get("servicio_id")
    if (cotizacion.get("negocio_id") != negocio_id or cotizacion.get("prestador_id") != prestador_id
            or (servicio_id is not None and servicio_cotizado != servicio_id)):
        contexto = "reserva" if bloquear else "selección"
        raise HTTPException(status_code=422, detail=f"La cotización no corresponde a esta {contexto}")

    # Compatibilidad con cotizaciones emitidas en los 30 minutos previos al despliegue.
    compacta = "version_catalogo" in cotizacion
    ids = cotizacion["extras_ids"] if compacta else [e["id"] for e in cotizacion.get("extras", [])]
    paquete = detalle_paquete(cursor, negocio_id, prestador_id, servicio_cotizado, ids, bloquear=bloquear)
    if compacta:
        vigente = resumen_cotizacion(paquete)
    else:
        campos = ("precio_base", "duracion_base", "precio_total", "duracion_min", "extras")
        vigente = {campo: paquete[campo] for campo in campos}
    if any(valor != cotizacion.get(campo) for campo, valor in vigente.items()):
        raise HTTPException(status_code=409, detail="El nombre, el precio o la duración cambió. Vuelve a cotizar.")
    return paquete
