"""
Panel del dueño (Fase 3). Todo se filtra por el negocio del token: un dueño
nunca ve ni toca datos de otro negocio, aunque adivine ids.
"""
import os
import logging
import json
import secrets
import io
import hashlib
from urllib.parse import quote
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Request, Response, Depends, HTTPException, Query, UploadFile, File
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from mysql.connector import IntegrityError
from database import conectar_bd, cerrar_recursos, revertir_transaccion, es_error_bloqueo_mysql
from auth import get_current_user, con_plan_vencido, limiter
from models import (CorreccionTelefono, TokenData, EstadoCita, PrestadorDatos, ServicioDatos, ServicioVarianteDatos,
                    ServicioExtraDatos, CotizarServicio, CambioHorario, BloqueoNuevo, Apariencia, CitaPanel,
                    Reprogramacion, SuscripcionPush, EndpointPush, TelefonoBloqueado)
from helpers import _require_dueno
import push
import proteccion_reservas
from zoneinfo import ZoneInfo
from zonas import CENTRO, Zona, instante, local, revisar
from suscripciones import verificar_alta
from disponibilidad import ahora_mx, horas_libres, PASO_MIN, DIAS_PANEL, DIAS_CLIENTE, ANTELACION_MIN
from reglas_citas import (NO_DISPONIBLE, resumen_cotizacion, detalle_paquete, duracion_cita,
                          validar_prestador_historico, hhmm, intervalo_cita,
                          paquete_con_cotizacion, ya_empezo, registrar_movimiento)
from cotizaciones import crear_cotizacion, CotizacionInvalida

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/panel", dependencies=[Depends(_require_dueno)])

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class CambioZona(BaseModel):
    zona_horaria: Zona
    confirmar: str | None = Field(default=None, max_length=64)


@router.put("/zona")
def cambiar_zona(datos: CambioZona, user: TokenData = Depends(get_current_user)):
    with conectar_bd() as conexion, conexion.cursor(dictionary=True) as cursor:
        conexion.start_transaction(isolation_level="READ COMMITTED")
        cursor.execute("SELECT zona_horaria FROM negocios WHERE id=%s FOR UPDATE", (user.id_negocio,))
        previa = cursor.fetchone()["zona_horaria"]
        nueva = datos.zona_horaria
        if nueva == previa:
            return {"zona_horaria": previa}
        ahora = ahora_mx()
        cursor.execute("""
            SELECT id, fecha, hora_inicio, hora_fin FROM citas
            WHERE negocio_id=%s AND estado='activa' AND TIMESTAMP(fecha,hora_fin)>%s
            ORDER BY fecha, hora_inicio, id
        """, (user.id_negocio, min(local(ahora, previa), local(ahora, nueva))))
        citas = cursor.fetchall()
        firma = hashlib.sha256(json.dumps([user.id_negocio, previa, nueva, citas], default=str).encode()).hexdigest()
        if citas and datos.confirmar != firma:
            raise HTTPException(409, detail={
                "codigo": "CONFIRMAR_ZONA", "confirmar": firma, "cantidad": len(citas),
                "revisar": [f"{c['fecha']} {hhmm(c['hora_inicio'])}" for c in citas if revisar(c, nueva)],
            })
        cursor.execute("UPDATE negocios SET zona_horaria=%s WHERE id=%s", (nueva, user.id_negocio))
        conexion.commit()
        return {"zona_horaria": nueva}


def comprobar_zona(cursor, user):
    cursor.execute("SELECT zona_horaria FROM negocios WHERE id=%s FOR SHARE", (user.id_negocio,))
    if cursor.fetchone()["zona_horaria"] != user.zona_horaria:
        raise HTTPException(409, "Cambió la zona del negocio. Recarga la agenda.")


class RevisionPublicacion(BaseModel):
    zona_horaria: Zona
    precios: Literal[True]
    equipo: Literal[True]
    horarios: Literal[True]
    contacto: Literal[True]


@router.put("/publicar")
def publicar(datos: RevisionPublicacion, user: TokenData = Depends(get_current_user)):
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction()
        cursor.execute("SELECT publicado, whatsapp, zona_horaria FROM negocios WHERE id=%s FOR UPDATE", (user.id_negocio,))
        negocio = cursor.fetchone()
        if not negocio["publicado"]:
            if datos.zona_horaria != negocio["zona_horaria"]:
                raise HTTPException(409, "Confirma de nuevo la zona horaria actual del negocio.")
            if not negocio["whatsapp"]:
                raise HTTPException(409, "Configura el WhatsApp en Apariencia antes de publicar.")
            cursor.execute("""
                SELECT p.id, EXISTS(SELECT 1 FROM horarios h WHERE h.prestador_id=p.id) AS horario,
                       EXISTS(SELECT 1 FROM prestador_servicios ps
                              JOIN servicios s ON s.id=ps.servicio_id AND s.activo=1
                              LEFT JOIN servicios raiz ON raiz.id=s.padre_id
                              WHERE ps.prestador_id=p.id AND ps.negocio_id=p.negocio_id
                              AND (s.padre_id IS NULL OR raiz.activo=1)) AS servicio
                FROM prestadores p WHERE p.negocio_id=%s AND p.activo=1
            """, (user.id_negocio,))
            equipo = cursor.fetchall()
            if not equipo or not all(p["horario"] and p["servicio"] for p in equipo):
                raise HTTPException(409, "Asigna al menos un servicio activo y un horario a cada profesional activo.")
            cursor.execute("UPDATE negocios SET publicado=1, publicado_el=%s WHERE id=%s",
                           (local(ahora_mx(), user.zona_horaria).date(), user.id_negocio))
        conexion.commit()
        return {"publicado": True}
    except Exception:
        revertir_transaccion(conexion, "publicar")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _prestador_del_negocio(cursor, id_negocio: int, prestador_id: int):
    cursor.execute("SELECT id FROM prestadores WHERE id = %s AND negocio_id = %s", (prestador_id, id_negocio))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="Prestador no encontrado")


def _bloquear_prestador(cursor, id_negocio: int, prestador_id: int):
    """Serializa cambios de disponibilidad con reservas y reprogramaciones del prestador."""
    cursor.execute(
        "SELECT id FROM prestadores WHERE id = %s AND negocio_id = %s FOR UPDATE",
        (prestador_id, id_negocio)
    )
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="Prestador no encontrado")


def _bloquear_familia_servicio(cursor, id_negocio: int, servicio_id: int):
    """Bloquea prestadores afectados y la familia servicio/variantes en orden estable."""
    cursor.execute(
        "SELECT padre_id FROM servicios WHERE id = %s AND negocio_id = %s",
        (servicio_id, id_negocio)
    )
    fila = cursor.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Servicio no encontrado")
    raiz_id = int(fila["padre_id"] or servicio_id)

    # Mismo orden de candados que una reserva: primero prestadores, después catálogo.
    cursor.execute("""
        SELECT DISTINCT p.id
        FROM prestadores p
        JOIN prestador_servicios ps ON ps.prestador_id = p.id AND ps.negocio_id = p.negocio_id
        JOIN servicios s ON s.id = ps.servicio_id AND s.negocio_id = ps.negocio_id
        WHERE p.negocio_id = %s AND ps.negocio_id = %s AND (s.id = %s OR s.padre_id = %s)
        ORDER BY p.id
    """, (id_negocio, id_negocio, raiz_id, raiz_id))
    for prestador in cursor.fetchall():
        _bloquear_prestador(cursor, id_negocio, prestador["id"])

    cursor.execute(
        "SELECT id FROM servicios WHERE negocio_id = %s AND (id = %s OR padre_id = %s) "
        "ORDER BY id FOR UPDATE",
        (id_negocio, raiz_id, raiz_id)
    )
    cursor.fetchall()
    return raiz_id


def _avisar_retiro(cursor, user, datos, *, servicio=None, prestador=None):
    """El primer PUT con compromisos se rechaza antes de escribir. Revalidar tras confirmar."""
    if servicio is not None and datos.activo:
        return
    filtro = "AND (s.id = %s OR s.padre_id = %s) AND s.activo = 1"
    params = [servicio, servicio]
    if prestador is not None:
        filtro = """AND c.prestador_id = %s AND EXISTS (
            SELECT 1 FROM prestador_servicios ps WHERE ps.negocio_id = c.negocio_id
            AND ps.prestador_id = c.prestador_id AND ps.servicio_id IN (s.id, s.padre_id))"""
        params = [prestador]
    cursor.execute("""
        SELECT c.id, c.fecha, c.hora_inicio, c.cliente_nombre, c.servicio_id, s.padre_id,
               COALESCE(c.servicio_nombre, s.nombre) AS servicio
        FROM citas c JOIN servicios s ON s.negocio_id = c.negocio_id AND s.id = c.servicio_id
        WHERE c.negocio_id = %s AND c.estado = 'activa' AND TIMESTAMP(c.fecha,c.hora_inicio) > %s
    """ + filtro + " ORDER BY c.fecha, c.hora_inicio, c.id", (user.id_negocio, local(ahora_mx(), user.zona_horaria), *params))
    filas = cursor.fetchall()
    if prestador is not None:
        ids = set(datos.servicio_ids)
        filas = [c for c in filas if c["servicio_id"] not in ids and c["padre_id"] not in ids]
    if not filas:
        return
    firma = hashlib.sha256(str([(c["id"], c["fecha"], c["hora_inicio"]) for c in filas]).encode()).hexdigest()
    if datos.confirmar_afectadas != firma:
        citas = [] if user.desde_admin else [
            f'{c["fecha"]} {hhmm(c["hora_inicio"])} · {c["cliente_nombre"]} · {c["servicio"]}' for c in filas]
        raise HTTPException(409, {"codigo": "CONFIRMAR_RETIRO", "cantidad": len(filas),
                                  "citas": citas, "firma": firma})


def _validar_servicios(cursor, id_negocio: int, servicio_ids: list[int]):
    ids = list(set(servicio_ids))
    if not ids:
        return ids
    cursor.execute(
        f"SELECT COUNT(*) AS n FROM servicios WHERE negocio_id = %s AND id IN ({','.join(['%s'] * len(ids))})",
        [id_negocio] + ids
    )
    if cursor.fetchone()['n'] != len(ids):
        raise HTTPException(status_code=400, detail="Uno o más servicios no pertenecen a este negocio")
    return ids


def _guardar_servicios_prestador(cursor, id_negocio: int, prestador_id: int, servicio_ids: list[int]):
    cursor.execute(
        "DELETE FROM prestador_servicios WHERE negocio_id = %s AND prestador_id = %s",
        (id_negocio, prestador_id)
    )
    for sid in servicio_ids:
        cursor.execute(
            "INSERT INTO prestador_servicios (negocio_id, prestador_id, servicio_id) VALUES (%s, %s, %s)",
            (id_negocio, prestador_id, sid)
        )


def _a_minutos(hhmm: str) -> int:
    h, m = hhmm.split(":")[:2]
    return int(h) * 60 + int(m)


def _adjuntar_extras(cursor, id_negocio: int, citas: list[dict]) -> list[dict]:
    """Carga en una sola consulta los extras históricos de las citas del panel."""
    ids = [int(c["id"]) for c in citas]
    if not ids:
        return citas
    placeholders = ",".join(["%s"] * len(ids))
    cursor.execute(
        f"SELECT cita_id, nombre, precio, duracion_min FROM cita_extras "
        f"WHERE negocio_id = %s AND cita_id IN ({placeholders}) ORDER BY id",
        [id_negocio, *ids]
    )
    por_cita = {}
    for extra in cursor.fetchall():
        por_cita.setdefault(extra["cita_id"], []).append({
            "nombre": extra["nombre"], "precio": float(extra["precio"]),
            "duracion_min": int(extra["duracion_min"]),
        })
    for cita in citas:
        cita["extras"] = por_cita.get(cita["id"], [])
    return citas


def _fila_cita(c: dict) -> dict:
    return {
        "id": c['id'],
        "version": c["version"],
        "fecha": c['fecha'].isoformat(),
        "hora_inicio": hhmm(c['hora_inicio']),
        "hora_fin": hhmm(c['hora_fin']),
        "estado": c['estado'],
        "cliente_nombre": c['cliente_nombre'],
        "cliente_telefono": c['cliente_telefono'],
        "prestador_id": c['prestador_id'],
        "servicio_id": c['servicio_id'],
        "prestador": c['prestador'],
        "servicio": c['servicio'],
        "precio": float(c['precio']),
        "extras": c.get("extras", []),
        "recordatorio_enviado": bool(c['recordatorio_enviado']),
        "token": c['token'],
    }


SQL_CITAS = """
    SELECT c.id, c.fecha, c.hora_inicio, c.hora_fin, c.estado,
           (SELECT COUNT(*) FROM movimientos_cita m WHERE m.negocio_id=c.negocio_id AND m.cita_id=c.id) AS version, c.cliente_nombre, c.cliente_telefono,
           c.prestador_id, c.servicio_id, c.recordatorio_enviado, c.token,
           COALESCE(c.prestador_nombre, p.nombre) AS prestador,
           COALESCE(c.servicio_nombre, s.nombre) AS servicio, COALESCE(c.precio, s.precio) AS precio
    FROM citas c
    JOIN prestadores p ON p.id = c.prestador_id AND p.negocio_id = c.negocio_id
    JOIN servicios s ON s.id = c.servicio_id AND s.negocio_id = c.negocio_id
    WHERE c.negocio_id = %s
"""

def _citas_pendientes(cursor, id_negocio: int, prestador_id: int, zona=CENTRO) -> list[dict]:
    """Citas activas de un prestador que todavía no empiezan (cursor dictionary=True)."""
    ahora = local(ahora_mx(), zona)
    cursor.execute(SQL_CITAS + " AND c.prestador_id = %s AND c.estado = 'activa' AND c.fecha >= %s "
                   "AND TIMESTAMP(c.fecha, c.hora_inicio) > %s ORDER BY c.fecha, c.hora_inicio",
                   (id_negocio, prestador_id, ahora.date(), ahora))
    return cursor.fetchall()

# ─── Agenda ───────────────────────────────────────────────────────────────────
@router.get("/resumen")
def resumen(periodo: Literal["hoy", "semana", "mes"] = "hoy", user: TokenData = Depends(get_current_user)):
    """Importes de agenda según la fecha local de la cita. No acredita pagos."""
    _require_dueno(user)
    hoy = local(ahora_mx(), user.zona_horaria).date()
    desde = hasta = hoy
    if periodo == "semana":
        desde = hoy - timedelta(days=hoy.weekday())
        hasta = desde + timedelta(days=6)
    elif periodo == "mes":
        desde = hoy.replace(day=1)
        hasta = hoy.replace(day=monthrange(hoy.year, hoy.month)[1])

    # El precio guardado incluye los extras. Cada cita se suma una sola vez.
    rango = (user.id_negocio, desde, hasta)
    with conectar_bd() as conexion, conexion.cursor(dictionary=True) as cursor:
        cursor.execute("""
            SELECT estado, COUNT(*) AS cantidad, SUM(precio) AS importe
            FROM citas WHERE negocio_id=%s AND fecha BETWEEN %s AND %s GROUP BY estado
        """, rango)
        estados = {fila["estado"]: fila for fila in cursor.fetchall()}

        # Incluye también a quien salió del equipo después de atender citas del periodo.
        cursor.execute("""
            SELECT n.tipo, p.nombre, COUNT(c.id) AS servicios, COALESCE(SUM(c.precio), 0) AS ventas
            FROM prestadores p JOIN negocios n ON n.id=p.negocio_id
            LEFT JOIN citas c ON c.negocio_id=p.negocio_id AND c.prestador_id=p.id
                AND c.estado='completada' AND c.fecha BETWEEN %s AND %s
            WHERE p.negocio_id=%s
            GROUP BY n.tipo, p.id, p.nombre, p.activo
            HAVING p.activo=1 OR COUNT(c.id)>0
            ORDER BY ventas DESC, p.nombre, p.id
        """, (desde, hasta, user.id_negocio))
        equipo = cursor.fetchall()
        tipo = equipo[0]["tipo"] if equipo else None
        for persona in equipo:
            del persona["tipo"]

        # Cada variante tiene su propio id. Usa el último nombre registrado en el periodo.
        cursor.execute("""
            SELECT CONCAT_WS(' · ', raiz.nombre, COALESCE(c.servicio_nombre, s.nombre)) AS nombre, t.cantidad
            FROM (
                SELECT negocio_id, servicio_id, MAX(id) AS ultima, COUNT(*) AS cantidad
                FROM citas WHERE negocio_id=%s AND fecha BETWEEN %s AND %s AND estado='completada'
                GROUP BY negocio_id, servicio_id
            ) t
            JOIN citas c ON c.negocio_id=t.negocio_id AND c.id=t.ultima
            JOIN servicios s ON s.negocio_id=t.negocio_id AND s.id=t.servicio_id
            LEFT JOIN servicios raiz ON raiz.negocio_id=s.negocio_id AND raiz.id=s.padre_id
            ORDER BY t.cantidad DESC, nombre, s.id LIMIT 3
        """, rango)
        pedidos = cursor.fetchall()

    cero = {"cantidad": 0, "importe": 0}
    completas = estados.get("completada", cero)
    datos = {
        "desde": desde, "hasta": hasta, "tipo": tipo,
        "ventas": completas["importe"], "servicios": completas["cantidad"],
        "cancelaciones": estados.get("cancelada", cero)["cantidad"],
        "no_llegaron": estados.get("no_llego", cero)["cantidad"],
        "profesionales": equipo if len(equipo) > 1 else [], "mas_pedidos": pedidos,
    }
    if periodo == "hoy":
        activas = estados.get("activa", cero)
        datos["por_cobrar"] = {"cantidad": activas["cantidad"], "importe": activas["importe"]}
    return datos


def _tiempo_agenda(cita, zona):
    revision = revisar(cita, zona)
    inicio = datetime.combine(cita["fecha"], datetime.min.time()) + cita["hora_inicio"]
    return {"revisar_zona": revision, "inicio_utc": None if revision else instante(inicio, zona).timestamp()}


@router.get("/agenda")
@con_plan_vencido
def agenda(response: Response, fecha: date | None = None, dias: int = Query(default=1, ge=1, le=14),
           prestador_id: int | None = None, user: TokenData = Depends(get_current_user)):
    """Citas de `fecha` (hoy si no viene) y los `dias` siguientes, de todos los estados."""
    _require_dueno(user)
    desde = fecha or local(ahora_mx(), user.zona_horaria).date()
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        pico = proteccion_reservas.alerta(cursor, user.id_negocio)
        if pico:
            response.headers["X-Volumen-Reservas"] = str(pico)
            logger.warning("operacion=volumen_reservas")
        sql = SQL_CITAS + " AND c.fecha >= %s AND c.fecha < %s"
        params = [user.id_negocio, desde, desde + timedelta(days=dias)]
        if prestador_id:
            sql += " AND c.prestador_id = %s"
            params.append(prestador_id)
        cursor.execute(sql + " ORDER BY c.fecha, c.hora_inicio, p.nombre", params)
        citas = _adjuntar_extras(cursor, user.id_negocio, cursor.fetchall())
        return [{**_fila_cita(c), **_tiempo_agenda(c, user.zona_horaria)} for c in citas]
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/citas/{id_cita}/renovar-enlace")
def renovar_enlace(id_cita: int, correccion: CorreccionTelefono | None = None, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT c.estado, c.fecha, c.hora_inicio, c.token, n.slug
            FROM citas c JOIN negocios n ON n.id = c.negocio_id
            WHERE c.id = %s AND c.negocio_id = %s FOR UPDATE OF c
        """, (id_cita, user.id_negocio))
        cita = cursor.fetchone()
        if not cita:
            raise HTTPException(status_code=404, detail="Cita no encontrada")
        if cita["estado"] != "activa" or ya_empezo(cita, user.zona_horaria):
            raise HTTPException(status_code=409, detail="Solo puedes renovar el enlace de una cita próxima")
        if correccion:
            if correccion.token_actual != cita["token"]:
                raise HTTPException(409, "El contacto o el enlace cambió. Actualiza la agenda.")
            cursor.execute("UPDATE citas SET cliente_telefono=%s, recordatorio_enviado=0 "
                           "WHERE id=%s AND negocio_id=%s", (correccion.telefono, id_cita, user.id_negocio))
        token = secrets.token_hex(16)
        cursor.execute("UPDATE citas SET token=%s WHERE id=%s AND negocio_id=%s",
                       (token, id_cita, user.id_negocio))
        conexion.commit()
        return {"token": token, "slug": cita["slug"]}
    except Exception:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/citas/{id_cita}/estado")
@con_plan_vencido
def cambiar_estado_cita(id_cita: int, datos: EstadoCita, user: TokenData = Depends(get_current_user)):
    """Cancelar, marcar «no llegó» o «completada». Una cita cancelada ya no se revive
    (su hora pudo haberla tomado alguien más)."""
    _require_dueno(user)
    if user.plan_vencido and datos.estado != "cancelada":
        raise HTTPException(status_code=402, detail="Con el plan vencido solo puedes consultar y cancelar citas.")
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT estado, fecha, hora_inicio FROM citas WHERE id = %s AND negocio_id = %s FOR UPDATE",
                       (id_cita, user.id_negocio))
        cita = cursor.fetchone()
        if not cita:
            raise HTTPException(status_code=404, detail="Cita no encontrada")
        if cita['estado'] == 'cancelada':
            raise HTTPException(status_code=409, detail="La cita ya estaba cancelada")
        if datos.estado in ('completada', 'no_llego') and not ya_empezo(cita, user.zona_horaria):
            raise HTTPException(status_code=409, detail="La cita aún no empieza; no se puede marcar así")
        if datos.estado == 'cancelada' and cita['estado'] != 'activa':
            raise HTTPException(status_code=409, detail="Solo se puede cancelar una cita activa")
        cursor.execute("UPDATE citas SET estado = %s WHERE id = %s AND negocio_id = %s",
                       (datos.estado, id_cita, user.id_negocio))
        conexion.commit()
        return {"mensaje": "Cita actualizada", "estado": datos.estado}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al cambiar el estado de la cita")
        raise HTTPException(status_code=500, detail="No se pudo actualizar la cita")
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Agendar y mover citas desde el panel ─────────────────────────────────────
# El dueño no necesita 30 min de anticipación: puede anotar el turno que ya está corriendo.
ANTELACION_PANEL = 1 - PASO_MIN


@router.get("/horas_libres")
def horas_libres_panel(prestador_id: int, servicio_id: int, fecha: date, cita_id: int | None = None,
                       ensayo: bool = False,
                       cotizacion: str | None = None, user: TokenData = Depends(get_current_user)):
    """Con cita_id (al reprogramar), esa cita no cuenta como ocupada."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        if cita_id is not None:  # al mover se respeta la duración histórica de esa cita
            if cotizacion is not None:
                raise HTTPException(status_code=422, detail="Una cita existente conserva su duración original")
            cursor.execute(
                "SELECT prestador_id, servicio_id, estado, fecha, hora_inicio, hora_fin FROM citas "
                "WHERE id = %s AND negocio_id = %s",
                (cita_id, user.id_negocio),
            )
            cita = cursor.fetchone()
            if not cita:
                raise HTTPException(status_code=404, detail="Cita no encontrada")
            if cita["prestador_id"] != prestador_id or cita["servicio_id"] != servicio_id:
                raise HTTPException(status_code=422, detail="La cita no corresponde a esta selección")
            if cita["estado"] != "activa":
                raise HTTPException(status_code=409, detail="Solo se puede mover una cita activa")
            if cita["fecha"] < local(ahora_mx(), user.zona_horaria).date():
                raise HTTPException(409, "Cierra la cita anterior y crea una nueva.")
            # Una cita histórica del servicio padre sigue siendo movible aunque
            # después se hayan agregado variantes al catálogo.
            validar_prestador_historico(cursor, user.id_negocio, prestador_id)
            duracion = duracion_cita(cita)
        elif cotizacion is not None:
            paquete = paquete_con_cotizacion(cursor, user.id_negocio, prestador_id, servicio_id, cotizacion)
            duracion = paquete["duracion_min"]
        else:
            # Para una cita nueva, el servicio padre no es seleccionable si tiene variantes.
            paquete = detalle_paquete(cursor, user.id_negocio, prestador_id, servicio_id)
            duracion = paquete["duracion_min"]
        return {"horas": horas_libres(cursor, prestador_id, fecha, duracion, excluir_cita_id=cita_id,
                                      antelacion_min=ANTELACION_MIN if ensayo else ANTELACION_PANEL,
                                      max_dias=DIAS_CLIENTE if ensayo else DIAS_PANEL, zona=user.zona_horaria)}
    finally:
        cerrar_recursos(cursor, conexion)



@router.post("/cotizar")
def cotizar_desde_panel(datos: CotizarServicio, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        paquete = detalle_paquete(cursor, user.id_negocio, datos.prestador_id,
                                   datos.servicio_id, datos.extras_ids)
        payload = {"negocio_id": int(user.id_negocio), "prestador_id": int(datos.prestador_id),
                   **resumen_cotizacion(paquete)}
        try:
            token = crear_cotizacion(payload)
        except CotizacionInvalida:
            raise HTTPException(status_code=503, detail="Las cotizaciones seguras no están configuradas")
        servicio = " · ".join(filter(None, (paquete["raiz_nombre"], paquete["servicio_nombre"])))
        return {"cotizacion_token": token, "precio": float(paquete["precio_total"]),
                "servicio": servicio, "prestador": paquete["prestador_nombre"],
                "duracion_min": paquete["duracion_min"], "extras": paquete["extras"]}
    finally:
        cerrar_recursos(cursor, conexion)

@router.post("/citas")
def agendar_desde_panel(datos: CitaPanel, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        comprobar_zona(cursor, user)
        if datos.cotizacion_token:
            paquete = paquete_con_cotizacion(cursor, user.id_negocio, datos.prestador_id,
                                              datos.servicio_id, datos.cotizacion_token, bloquear=True)
        else:
            paquete = detalle_paquete(cursor, user.id_negocio, datos.prestador_id,
                                      datos.servicio_id, bloquear=True)
        duracion = paquete["duracion_min"]
        if datos.hora not in horas_libres(cursor, datos.prestador_id, datos.fecha, duracion,
                                          antelacion_min=ANTELACION_PANEL, max_dias=DIAS_PANEL, zona=user.zona_horaria):
            raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
        inicio, fin = intervalo_cita(datos.hora, duracion)
        token = secrets.token_hex(16)
        cursor.execute("""
            INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre,
                               cliente_telefono, fecha, hora_inicio, hora_fin, token, precio,
                               servicio_nombre, prestador_nombre)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (user.id_negocio, datos.prestador_id, datos.servicio_id, datos.cliente_nombre,
              datos.cliente_telefono, datos.fecha, inicio, fin, token,
              paquete["precio_total"], paquete["servicio_nombre"], paquete["prestador_nombre"]))
        id_cita = cursor.lastrowid
        for extra in paquete["extras"]:
            cursor.execute("""
                INSERT INTO cita_extras (negocio_id, cita_id, extra_id, nombre, precio, duracion_min)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (user.id_negocio, id_cita, extra["id"], extra["nombre"],
                  extra["precio"], extra["duracion_min"]))
        # Reutiliza los valores que se acaban de insertar, sin otra lectura ni cálculos en el cliente.
        cita = {
            "id": id_cita, "version": 0, "estado": "activa", "recordatorio_enviado": False,
            "fecha": datos.fecha, "hora_inicio": inicio, "hora_fin": fin, "token": token,
            "cliente_nombre": datos.cliente_nombre, "cliente_telefono": datos.cliente_telefono,
            "prestador_id": datos.prestador_id, "prestador": paquete["prestador_nombre"],
            "servicio_id": datos.servicio_id, "servicio": paquete["servicio_nombre"],
            "precio": paquete["precio_total"],
            "extras": [{"nombre": e["nombre"], "precio": float(e["precio"]), "duracion_min": e["duracion_min"]}
                       for e in paquete["extras"]],
        }
        tarjeta = {**_fila_cita(cita), **_tiempo_agenda(cita, user.zona_horaria)}
        conexion.commit()
        return {"mensaje": "Cita agendada", "id": id_cita, "cita": tarjeta}
    except IntegrityError:
        revertir_transaccion(conexion, "routers/panel.py")
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al agendar cita desde el panel")
        raise HTTPException(status_code=500, detail="No se pudo agendar la cita")
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/citas/{id_cita}/reprogramar")
def reprogramar_desde_panel(id_cita: int, datos: Reprogramacion, user: TokenData = Depends(get_current_user)):
    """Mismo prestador y servicio, nueva fecha u hora."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        comprobar_zona(cursor, user)
        sql = ("SELECT prestador_id, servicio_id, estado, fecha, hora_inicio, hora_fin, "
               "(SELECT COUNT(*) FROM movimientos_cita m WHERE m.negocio_id=c.negocio_id AND m.cita_id=c.id) AS version FROM citas c "
               "WHERE id = %s AND negocio_id = %s")
        cursor.execute(sql, (id_cita, user.id_negocio))
        cita = cursor.fetchone()
        if not cita:
            raise HTTPException(status_code=404, detail="Cita no encontrada")
        # Mismo orden de candados que la página pública: primero prestador, luego cita
        validar_prestador_historico(cursor, user.id_negocio, cita['prestador_id'], bloquear=True)
        cursor.execute(sql + " FOR UPDATE", (id_cita, user.id_negocio))
        cita = cursor.fetchone()
        if not cita:
            raise HTTPException(status_code=404, detail="Cita no encontrada")
        if cita['estado'] != 'activa':
            raise HTTPException(status_code=409, detail="Solo se puede mover una cita activa")
        if datos.version_esperada != cita["version"]:
            raise HTTPException(409, "La cita cambió. Vuelve a abrirla antes de moverla.")
        duracion = duracion_cita(cita)
        if datos.fecha == cita["fecha"] and datos.hora == hhmm(cita["hora_inicio"]):
            conexion.rollback()
            return {"mensaje": "Cita sin cambios", "sin_cambios": True}
        hoy = local(ahora_mx(), user.zona_horaria).date()
        if cita["fecha"] < hoy:
            raise HTTPException(409, "Cierra la cita anterior y crea una nueva.")
        if cita["fecha"] == hoy and not datos.confirmar_hoy:
            raise HTTPException(409, "Confirma el cambio de la cita de hoy.")
        if datos.hora not in horas_libres(cursor, cita['prestador_id'], datos.fecha, duracion,
                                          excluir_cita_id=id_cita, antelacion_min=ANTELACION_PANEL, max_dias=DIAS_PANEL, zona=user.zona_horaria):
            raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
        inicio, fin = intervalo_cita(datos.hora, duracion)
        registrar_movimiento(cursor, user.id_negocio, id_cita, cita, datos, "panel")
        cursor.execute("UPDATE citas SET fecha = %s, hora_inicio = %s, hora_fin = %s, recordatorio_enviado = 0 "
                       "WHERE id = %s", (datos.fecha, inicio, fin, id_cita))
        tiempos = _tiempo_agenda({"fecha": datos.fecha, "hora_inicio": inicio, "hora_fin": fin}, user.zona_horaria)
        conexion.commit()
        return {"mensaje": "Cita reprogramada", "horario": {
            "fecha": datos.fecha.isoformat(), "hora_inicio": hhmm(inicio), "hora_fin": hhmm(fin),
            "version": cita["version"] + 1, "recordatorio_enviado": False, **tiempos,
        }}
    except IntegrityError:
        revertir_transaccion(conexion, "routers/panel.py")
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al reprogramar cita desde el panel")
        raise HTTPException(status_code=500, detail="No se pudo reprogramar la cita")
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Recordatorios ────────────────────────────────────────────────────────────
@router.get("/recordatorios")
def recordatorios(fecha: date | None = None, user: TokenData = Depends(get_current_user)):
    """Citas activas del día con el enlace de WhatsApp y el mensaje ya escrito.
    El dueño toca el botón, se abre WhatsApp y después marca «enviado»."""
    _require_dueno(user)
    ahora = local(ahora_mx(), user.zona_horaria)
    dia = fecha or ahora.date()
    if dia < ahora.date():
        return []
    url_publica = (os.getenv("URL_PUBLICA", "").rstrip("/") if os.getenv("ENV") == "development"
                   else "https://citas.sancodex.com")
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT nombre, slug FROM negocios WHERE id = %s", (user.id_negocio,))
        fila_negocio = cursor.fetchone()
        negocio = fila_negocio['nombre']
        slug = fila_negocio['slug']
        consulta = SQL_CITAS + " AND c.fecha = %s AND c.estado = 'activa' AND c.cliente_telefono <> ''"
        parametros = (user.id_negocio, dia)
        hoy = ahora.date()
        if dia == hoy:
            consulta += " AND c.hora_inicio > %s"
            parametros += (ahora.time(),)
        cursor.execute(consulta + " ORDER BY c.hora_inicio", parametros)
        cuando = "hoy" if dia == hoy else "mañana" if dia == hoy + timedelta(days=1) \
            else f"el {DIAS[dia.weekday()]} {dia.day:02d}/{dia.month:02d}"
        resultado = []
        for c in cursor.fetchall():
            fila = _fila_cita(c)
            mensaje = (f"Hola {c['cliente_nombre']}, te recordamos tu cita de {c['servicio']} "
                       f"{cuando} a las {fila['hora_inicio']} con {c['prestador']} en {negocio}.")
            if url_publica:
                mensaje += f" Si necesitas cancelar o cambiar la hora: {url_publica}/{slug}#t={c['token']}"
            fila["whatsapp_url"] = f"https://wa.me/52{c['cliente_telefono']}?text={quote(mensaje)}"
            resultado.append(fila)
        return resultado
    finally:
        cerrar_recursos(cursor, conexion)


class ConfirmarRecordatorio(Reprogramacion):
    token_actual: str | None = None


@router.put("/recordatorios/{id_cita}/enviado")
def marcar_recordatorio(id_cita: int, seleccion: ConfirmarRecordatorio | None = None,
                         user: TokenData = Depends(get_current_user)):
    """Registra la confirmación manual para el horario que mostró el panel."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction()
        cursor.execute(
            "SELECT fecha, hora_inicio, estado, cliente_telefono, token FROM citas "
            "WHERE id = %s AND negocio_id = %s FOR UPDATE", (id_cita, user.id_negocio)
        )
        cita = cursor.fetchone()
        if not cita:
            raise HTTPException(status_code=404, detail="Cita no encontrada")
        if cita["estado"] != "activa" or not cita["cliente_telefono"] or ya_empezo(cita, user.zona_horaria):
            raise HTTPException(status_code=409, detail="La cita ya no está disponible para recordar")
        if seleccion and seleccion.token_actual is not None and seleccion.token_actual != cita["token"]:
            raise HTTPException(409, "Cambió el contacto o el enlace. Revisa el recordatorio.")
        if seleccion and (seleccion.fecha != cita["fecha"] or seleccion.hora != hhmm(cita["hora_inicio"])):
            raise HTTPException(status_code=409, detail="La cita cambió de horario. Revisa el nuevo recordatorio.")

        cursor.execute("UPDATE citas SET recordatorio_enviado = 1 WHERE id = %s AND negocio_id = %s",
                       (id_cita, user.id_negocio))
        conexion.commit()
        return {"mensaje": "Envío marcado manualmente. Entrega sin confirmar."}
    except Exception:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Servicios ────────────────────────────────────────────────────────────────
@router.get("/servicios")
def listar_servicios(user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT id, padre_id, nombre, precio, duracion_min, activo FROM servicios "
                       "WHERE negocio_id = %s ORDER BY activo DESC, nombre", (user.id_negocio,))
        return [{**s, "precio": float(s['precio']), "activo": bool(s['activo'])} for s in cursor.fetchall()]
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/servicios")
def crear_servicio(datos: ServicioDatos, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute("INSERT INTO servicios (negocio_id, nombre, precio, duracion_min, activo) "
                       "VALUES (%s, %s, %s, %s, %s)",
                       (user.id_negocio, datos.nombre.strip(), datos.precio, datos.duracion_min, datos.activo))
        conexion.commit()
        return {"mensaje": "Servicio creado", "id": cursor.lastrowid}
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/servicios/{id_servicio}")
def actualizar_servicio(id_servicio: int, datos: ServicioDatos, user: TokenData = Depends(get_current_user)):
    """Para «borrar» un servicio se desactiva (activo=false): las citas viejas lo siguen usando."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        _bloquear_familia_servicio(cursor, user.id_negocio, id_servicio)
        _avisar_retiro(cursor, user, datos, servicio=id_servicio)
        cursor.execute("UPDATE servicios SET nombre = %s, precio = %s, duracion_min = %s, activo = %s "
                       "WHERE id = %s AND negocio_id = %s",
                       (datos.nombre.strip(), datos.precio, datos.duracion_min, datos.activo,
                        id_servicio, user.id_negocio))
        conexion.commit()
        return {"mensaje": "Servicio actualizado"}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al actualizar servicio")
        raise HTTPException(status_code=500, detail="No se pudo actualizar el servicio")
    finally:
        cerrar_recursos(cursor, conexion)



@router.post("/servicios/{id_servicio}/variantes")
def crear_variante_servicio(id_servicio: int, datos: ServicioVarianteDatos,
                            user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction()
        cursor.execute("SELECT id, padre_id FROM servicios WHERE id = %s AND negocio_id = %s",
                       (id_servicio, user.id_negocio))
        padre = cursor.fetchone()
        if not padre or padre["padre_id"] is not None:
            raise HTTPException(status_code=404, detail="Servicio principal no encontrado")
        _bloquear_familia_servicio(cursor, user.id_negocio, id_servicio)
        # La lectura inicial pudo ocurrir antes de esperar por el candado. Revalidar
        # el estado actual del padre después de adquirir los locks.
        cursor.execute(
            "SELECT activo FROM servicios WHERE id = %s AND negocio_id = %s AND padre_id IS NULL FOR UPDATE",
            (id_servicio, user.id_negocio))
        padre_actual = cursor.fetchone()
        if not padre_actual or not padre_actual["activo"]:
            raise HTTPException(status_code=409, detail="Activa el servicio principal antes de agregar variantes")
        cursor.execute(
            "INSERT INTO servicios (negocio_id, padre_id, nombre, precio, duracion_min, activo) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (user.id_negocio, id_servicio, datos.nombre.strip(), datos.precio,
             datos.duracion_min, datos.activo))
        conexion.commit()
        return {"mensaje": "Variante creada", "id": cursor.lastrowid}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al crear variante")
        raise HTTPException(status_code=500, detail="No se pudo crear la variante")
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/servicios/variantes/{id_variante}")
def actualizar_variante_servicio(id_variante: int, datos: ServicioVarianteDatos,
                                  user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        cursor.execute("SELECT 1 FROM servicios WHERE id = %s AND negocio_id = %s AND padre_id IS NOT NULL",
                       (id_variante, user.id_negocio))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Variante no encontrada")
        _bloquear_familia_servicio(cursor, user.id_negocio, id_variante)
        _avisar_retiro(cursor, user, datos, servicio=id_variante)
        cursor.execute(
            "UPDATE servicios SET nombre = %s, precio = %s, duracion_min = %s, activo = %s "
            "WHERE id = %s AND negocio_id = %s AND padre_id IS NOT NULL",
            (datos.nombre.strip(), datos.precio, datos.duracion_min, datos.activo,
             id_variante, user.id_negocio))
        conexion.commit()
        return {"mensaje": "Variante actualizada"}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al actualizar variante")
        raise HTTPException(status_code=500, detail="No se pudo actualizar la variante")
    finally:
        cerrar_recursos(cursor, conexion)


@router.get("/servicios/extras")
def listar_extras_servicios(user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, servicio_id, nombre, precio, duracion_min, activo, orden "
            "FROM servicio_extras WHERE negocio_id = %s ORDER BY servicio_id, orden, nombre",
            (user.id_negocio,))
        return [{**e, "precio": float(e["precio"]), "activo": bool(e["activo"])} for e in cursor.fetchall()]
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/servicios/{id_servicio}/extras")
def crear_extra_servicio(id_servicio: int, datos: ServicioExtraDatos,
                         user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction()
        cursor.execute("SELECT id, padre_id FROM servicios WHERE id = %s AND negocio_id = %s",
                       (id_servicio, user.id_negocio))
        servicio = cursor.fetchone()
        if not servicio or servicio["padre_id"] is not None:
            raise HTTPException(status_code=404, detail="Servicio principal no encontrado")
        _bloquear_familia_servicio(cursor, user.id_negocio, id_servicio)
        # Revalidar después de esperar por los locks: no crear extras bajo un padre
        # que fue desactivado concurrentemente.
        cursor.execute(
            "SELECT activo FROM servicios WHERE id = %s AND negocio_id = %s AND padre_id IS NULL FOR UPDATE",
            (id_servicio, user.id_negocio))
        servicio_actual = cursor.fetchone()
        if not servicio_actual or not servicio_actual["activo"]:
            raise HTTPException(status_code=409, detail="Activa el servicio principal antes de agregar extras")
        cursor.execute(
            "INSERT INTO servicio_extras (negocio_id, servicio_id, nombre, precio, duracion_min, activo) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (user.id_negocio, id_servicio, datos.nombre.strip(), datos.precio,
             datos.duracion_min, datos.activo))
        conexion.commit()
        return {"mensaje": "Extra creado", "id": cursor.lastrowid}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al crear extra")
        raise HTTPException(status_code=500, detail="No se pudo crear el extra")
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/servicios/extras/{id_extra}")
def actualizar_extra_servicio(id_extra: int, datos: ServicioExtraDatos,
                               user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction()
        cursor.execute("SELECT servicio_id FROM servicio_extras WHERE id = %s AND negocio_id = %s",
                       (id_extra, user.id_negocio))
        extra = cursor.fetchone()
        if not extra:
            raise HTTPException(status_code=404, detail="Extra no encontrado")
        _bloquear_familia_servicio(cursor, user.id_negocio, extra["servicio_id"])
        cursor.execute(
            "UPDATE servicio_extras SET nombre = %s, precio = %s, duracion_min = %s, activo = %s "
            "WHERE id = %s AND negocio_id = %s",
            (datos.nombre.strip(), datos.precio, datos.duracion_min, datos.activo,
             id_extra, user.id_negocio))
        conexion.commit()
        return {"mensaje": "Extra actualizado"}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al actualizar extra")
        raise HTTPException(status_code=500, detail="No se pudo actualizar el extra")
    finally:
        cerrar_recursos(cursor, conexion)

# ─── Prestadores ──────────────────────────────────────────────────────────────
@router.get("/prestadores")
def listar_prestadores(user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT p.id, p.nombre, p.activo,
                   EXISTS(SELECT 1 FROM horarios h WHERE h.prestador_id = p.id) AS tiene_horario
            FROM prestadores p WHERE p.negocio_id = %s ORDER BY p.activo DESC, p.nombre
        """, (user.id_negocio,))
        prestadores = cursor.fetchall()
        cursor.execute("""
            SELECT ps.prestador_id, ps.servicio_id FROM prestador_servicios ps
            JOIN prestadores p ON p.id = ps.prestador_id AND p.negocio_id = ps.negocio_id
            WHERE ps.negocio_id = %s
        """, (user.id_negocio,))
        servicios = {}
        for fila in cursor.fetchall():
            servicios.setdefault(fila['prestador_id'], []).append(fila['servicio_id'])
        return [{**p, "activo": bool(p['activo']), "tiene_horario": bool(p['tiene_horario']),
                 "servicio_ids": sorted(servicios.get(p['id'], []))}
                for p in prestadores]
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/prestadores")
def crear_prestador(datos: PrestadorDatos, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        if datos.activo:
            verificar_alta(cursor, user.id_negocio, ahora_mx().date())
        ids = _validar_servicios(cursor, user.id_negocio, datos.servicio_ids)
        cursor.execute("INSERT INTO prestadores (negocio_id, nombre, activo) VALUES (%s, %s, %s)",
                       (user.id_negocio, datos.nombre.strip(), datos.activo))
        prestador_id = cursor.lastrowid
        _guardar_servicios_prestador(cursor, user.id_negocio, prestador_id, ids)
        conexion.commit()
        return {"mensaje": "Prestador creado", "id": prestador_id}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al crear prestador")
        raise HTTPException(status_code=500, detail="Error al crear prestador")
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/prestadores/{prestador_id}")
def actualizar_prestador(prestador_id: int, datos: PrestadorDatos, user: TokenData = Depends(get_current_user)):
    """Para «borrar» un prestador se desactiva: sus citas viejas se conservan."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        # El bloqueo valida el negocio antes de leer las citas confirmadas durante la espera.
        conexion.start_transaction(isolation_level="READ COMMITTED")
        if datos.activo:
            verificar_alta(cursor, user.id_negocio, ahora_mx().date(), prestador_id)
        _bloquear_prestador(cursor, user.id_negocio, prestador_id)
        ids = _validar_servicios(cursor, user.id_negocio, datos.servicio_ids)
        _avisar_retiro(cursor, user, datos, prestador=prestador_id)
        cursor.execute("UPDATE prestadores SET nombre = %s, activo = %s WHERE id = %s AND negocio_id = %s",
                       (datos.nombre.strip(), datos.activo, prestador_id, user.id_negocio))
        _guardar_servicios_prestador(cursor, user.id_negocio, prestador_id, ids)
        # Al desactivar no se cancela nada: se avisa qué citas quedan para que el dueño decida
        afectadas = [] if datos.activo else [_fila_cita(c) for c in
                                             _citas_pendientes(cursor, user.id_negocio, prestador_id, user.zona_horaria)]
        conexion.commit()
        return {"mensaje": "Prestador actualizado", "citas_en_conflicto": afectadas}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al actualizar prestador")
        raise HTTPException(status_code=500, detail="Error al actualizar prestador")
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Horarios ─────────────────────────────────────────────────────────────────
@router.get("/prestadores/{prestador_id}/horarios")
def ver_horarios(prestador_id: int, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        _prestador_del_negocio(cursor, user.id_negocio, prestador_id)
        cursor.execute("SELECT dia_semana, hora_inicio, hora_fin FROM horarios WHERE prestador_id = %s "
                       "ORDER BY dia_semana, hora_inicio", (prestador_id,))
        return [{"dia_semana": h['dia_semana'], "hora_inicio": hhmm(h['hora_inicio']),
                 "hora_fin": hhmm(h['hora_fin'])} for h in cursor.fetchall()]
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/prestadores/{prestador_id}/horarios")
def guardar_horarios(prestador_id: int, cambio: CambioHorario, user: TokenData = Depends(get_current_user)):
    """Reemplaza la semana completa. Un día sin rangos = descansa.
    Se permiten turnos partidos (ej. 10–14 y 16–20), pero no que se enciman.
    No toca citas ya agendadas: si quedan fuera del horario nuevo, el dueño decide."""
    _require_dueno(user)
    rangos = cambio.rangos
    if len(rangos) > 50:
        raise HTTPException(status_code=400, detail="Demasiados rangos de horario")
    por_dia = {}
    for r in rangos:
        ini, fin = _a_minutos(r.hora_inicio), _a_minutos(r.hora_fin)
        if fin <= ini:
            raise HTTPException(status_code=400, detail=f"El {DIAS[r.dia_semana]}: la hora de salida debe ser después de la de entrada")
        por_dia.setdefault(r.dia_semana, []).append((ini, fin))
    for dia, lista in por_dia.items():
        lista.sort()
        if any(a[1] > b[0] for a, b in zip(lista, lista[1:])):
            raise HTTPException(status_code=400, detail=f"El {DIAS[dia]} tiene horarios que se enciman")

    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction()
        # Usa el mismo candado que agendar/reprogramar: evita aceptar reservas
        # con un horario antiguo mientras se guarda la nueva semana.
        _bloquear_prestador(cursor, user.id_negocio, prestador_id)
        cursor.execute("SELECT dia_semana, hora_inicio, hora_fin FROM horarios WHERE prestador_id = %s "
                       "ORDER BY dia_semana, hora_inicio FOR UPDATE", (prestador_id,))
        actual = [(h["dia_semana"], hhmm(h["hora_inicio"]), hhmm(h["hora_fin"])) for h in cursor.fetchall()]
        esperado = sorted((h.dia_semana, h.hora_inicio[:5], h.hora_fin[:5]) for h in cambio.version_esperada)
        if actual != esperado:
            raise HTTPException(409, "El horario cambió. Vuelve a cargarlo antes de guardar.")
        cursor.execute("DELETE FROM horarios WHERE prestador_id = %s", (prestador_id,))
        for r in rangos:
            cursor.execute("INSERT INTO horarios (prestador_id, dia_semana, hora_inicio, hora_fin) "
                           "VALUES (%s, %s, %s, %s)", (prestador_id, r.dia_semana, r.hora_inicio, r.hora_fin))
        # Citas que ya no caben completas en ningún turno de su día
        afectadas = []
        for c in _citas_pendientes(cursor, user.id_negocio, prestador_id, user.zona_horaria):
            ini, fin = (int(c[k].total_seconds() // 60) for k in ("hora_inicio", "hora_fin"))
            if not any(a <= ini and fin <= b for a, b in por_dia.get(c['fecha'].weekday(), [])):
                afectadas.append(_fila_cita(c))
        conexion.commit()
        return {"mensaje": "Horario guardado", "citas_en_conflicto": afectadas}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al guardar horarios")
        raise HTTPException(status_code=500, detail="Error al guardar horarios")
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Bloqueos ─────────────────────────────────────────────────────────────────
@router.get("/bloqueos")
def listar_bloqueos(user: TokenData = Depends(get_current_user)):
    """Bloqueos que todavía no terminan."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT b.id, b.prestador_id, p.nombre AS prestador, b.inicio, b.fin, b.motivo
            FROM bloqueos b JOIN prestadores p ON p.id = b.prestador_id
            WHERE p.negocio_id = %s AND b.fin > %s
            ORDER BY b.inicio
        """, (user.id_negocio, local(ahora_mx(), user.zona_horaria)))
        return [{**b, "inicio": b['inicio'].isoformat(timespec="minutes"),
                 "fin": b['fin'].isoformat(timespec="minutes")} for b in cursor.fetchall()]
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/bloqueos")
def crear_bloqueo(datos: BloqueoNuevo, user: TokenData = Depends(get_current_user)):
    """Crea el bloqueo y avisa qué citas activas quedan dentro (no las cancela solo:
    el dueño decide si las mueve o avisa al cliente)."""
    _require_dueno(user)
    def convertir(valor):
        return valor.astimezone(ZoneInfo(user.zona_horaria)).replace(tzinfo=None) if valor.tzinfo else valor

    try:
        inicio, fin = convertir(datos.inicio), convertir(datos.fin)
    except OverflowError as exc:
        raise HTTPException(422, "Fecha fuera de rango") from exc
    if fin <= inicio:
        raise HTTPException(status_code=400, detail="El fin del bloqueo debe ser después del inicio")
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        # El bloqueo del prestador serializa este cambio con cualquier reserva.
        _bloquear_prestador(cursor, user.id_negocio, datos.prestador_id)
        cursor.execute("INSERT INTO bloqueos (prestador_id, inicio, fin, motivo) VALUES (%s, %s, %s, %s)",
                       (datos.prestador_id, inicio, fin, (datos.motivo or "").strip() or None))
        id_bloqueo = cursor.lastrowid
        cursor.execute(SQL_CITAS + """
            AND c.prestador_id = %s AND c.estado = 'activa'
            AND TIMESTAMP(c.fecha, c.hora_inicio) < %s AND TIMESTAMP(c.fecha, c.hora_fin) > %s
            ORDER BY c.fecha, c.hora_inicio
        """, (user.id_negocio, datos.prestador_id, fin, inicio))
        choques = [_fila_cita(c) for c in cursor.fetchall()]
        conexion.commit()
        return {"mensaje": "Bloqueo creado", "id": id_bloqueo, "citas_en_conflicto": choques}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al crear bloqueo")
        raise HTTPException(status_code=500, detail="No se pudo crear el bloqueo")
    finally:
        cerrar_recursos(cursor, conexion)


@router.delete("/bloqueos/{id_bloqueo}")
def borrar_bloqueo(id_bloqueo: int, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        conexion.start_transaction(isolation_level="READ COMMITTED")
        # Primero se identifica el prestador del bloqueo dentro del tenant y se
        # toma su candado; después se elimina para mantener el orden de locks.
        cursor.execute("""
            SELECT p.id FROM bloqueos b
            JOIN prestadores p ON p.id = b.prestador_id
            WHERE b.id = %s AND p.negocio_id = %s
        """, (id_bloqueo, user.id_negocio))
        fila = cursor.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Bloqueo no encontrado")
        _bloquear_prestador(cursor, user.id_negocio, fila["id"])
        cursor.execute("DELETE FROM bloqueos WHERE id = %s", (id_bloqueo,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Bloqueo no encontrado")
        conexion.commit()
        return {"mensaje": "Bloqueo eliminado"}
    except HTTPException:
        revertir_transaccion(conexion, "routers/panel.py")
        raise
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al eliminar bloqueo")
        raise HTTPException(status_code=500, detail="No se pudo eliminar el bloqueo")
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Números bloqueados ───────────────────────────────────────────────────────
@router.get("/telefonos_bloqueados")
def listar_telefonos_bloqueados(user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, telefono, motivo FROM telefonos_bloqueados
            WHERE negocio_id = %s ORDER BY id DESC
        """, (user.id_negocio,))
        return cursor.fetchall()
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/telefonos_bloqueados")
def bloquear_telefono(datos: TelefonoBloqueado, user: TokenData = Depends(get_current_user)):
    """Bloquea un número solo en este negocio. No cancela citas que ya tenga: eso lo decide el dueño."""
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        motivo = (datos.motivo or "").strip() or None
        try:
            cursor.execute("INSERT INTO telefonos_bloqueados (negocio_id, telefono, motivo) VALUES (%s, %s, %s)",
                           (user.id_negocio, datos.telefono, motivo))
        except IntegrityError:
            raise HTTPException(status_code=409, detail="Ese número ya está bloqueado")
        id_nuevo = cursor.lastrowid
        conexion.commit()
        return {"mensaje": "Número bloqueado", "id": id_nuevo, "telefono": datos.telefono}
    finally:
        cerrar_recursos(cursor, conexion)


@router.delete("/telefonos_bloqueados/{id_bloqueado}")
def desbloquear_telefono(id_bloqueado: int, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM telefonos_bloqueados WHERE id = %s AND negocio_id = %s",
                       (id_bloqueado, user.id_negocio))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Número no encontrado")
        conexion.commit()
        return {"mensaje": "Número desbloqueado"}
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Apariencia ───────────────────────────────────────────────────────────────
CAMPOS_APARIENCIA = ("nombre", "whatsapp", "plantilla", "tema", "color_principal", "color_fondo",
                     "mensaje_bienvenida", "instagram", "direccion")


@router.get("/apariencia")
def ver_apariencia(user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute(f"SELECT slug, logo_url, portada_url, {', '.join(CAMPOS_APARIENCIA)} "
                       "FROM negocios WHERE id = %s", (user.id_negocio,))
        return cursor.fetchone()
    finally:
        cerrar_recursos(cursor, conexion)


@router.put("/apariencia")
def guardar_apariencia(datos: Apariencia, user: TokenData = Depends(get_current_user)):
    """El slug, el logo y la portada no se cambian aquí (el slug lo asigna el admin)."""
    _require_dueno(user)
    valores = datos.model_dump()
    for campo in ("nombre", "mensaje_bienvenida", "instagram", "direccion"):
        if isinstance(valores[campo], str):
            valores[campo] = valores[campo].strip() or None
    if not valores["nombre"]:
        raise HTTPException(status_code=400, detail="El nombre del negocio es obligatorio")
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute(
            f"UPDATE negocios SET {', '.join(f'{c} = %s' for c in CAMPOS_APARIENCIA)} WHERE id = %s",
            [valores[c] for c in CAMPOS_APARIENCIA] + [user.id_negocio]
        )
        conexion.commit()
        return {"mensaje": "Apariencia guardada"}
    except IntegrityError:
        revertir_transaccion(conexion, "routers/panel.py")
        raise HTTPException(status_code=409, detail="Ese WhatsApp ya está registrado en otro negocio")
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Contención MySQL (%s) durante operación transaccional", getattr(exc, "errno", "desconocido"))
            raise HTTPException(
                status_code=503,
                detail="La base de datos está ocupada. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": "2"},
            ) from exc
        logger.exception("Error al guardar apariencia")
        raise HTTPException(status_code=500, detail="No se pudo guardar la apariencia")
    finally:
        cerrar_recursos(cursor, conexion)



# ─── Logo y portada ───────────────────────────────────────────────────────────
MAX_IMAGEN = 1024 * 1024
MAX_LADO_IMAGEN = 4096
MAX_PIXELES_IMAGEN = 16_000_000


def _tipo_mime(datos: bytes) -> str | None:
    """Identifica el formato declarado por la firma binaria; SVG no se acepta."""
    if datos.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return None


def _normalizar_imagen(datos: bytes, mime_declarado: str) -> tuple[bytes, str]:
    """Decodifica y vuelve a codificar la imagen para descartar archivos falsos,
    metadatos y contenido adicional. Impone límites antes de cargar todos los píxeles."""
    formatos = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
    formato_esperado = formatos.get(mime_declarado)
    try:
        with Image.open(io.BytesIO(datos)) as original:
            if original.format != formato_esperado:
                raise ValueError("El formato de la imagen no coincide con su contenido")
            if getattr(original, "n_frames", 1) != 1:
                raise ValueError("No se aceptan imágenes animadas")
            ancho, alto = original.size
            if (ancho < 1 or alto < 1 or ancho > MAX_LADO_IMAGEN or alto > MAX_LADO_IMAGEN
                    or ancho * alto > MAX_PIXELES_IMAGEN):
                raise ValueError("La imagen supera las dimensiones permitidas")
            original.load()
            imagen = ImageOps.exif_transpose(original)
            if formato_esperado == "JPEG":
                imagen = imagen.convert("RGB")
            elif formato_esperado == "PNG" and imagen.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
                imagen = imagen.convert("RGBA")
            elif formato_esperado == "WEBP" and imagen.mode not in ("RGB", "RGBA"):
                imagen = imagen.convert("RGBA")
            salida = io.BytesIO()
            if formato_esperado == "JPEG":
                imagen.save(salida, format="JPEG", quality=90, optimize=True)
            elif formato_esperado == "PNG":
                imagen.save(salida, format="PNG", optimize=True)
            else:
                imagen.save(salida, format="WEBP", quality=90, method=4)
            normalizada = salida.getvalue()
            if not normalizada or len(normalizada) > MAX_IMAGEN:
                raise ValueError("La imagen procesada supera el tamaño permitido")
            return normalizada, mime_declarado
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("El archivo no contiene una imagen válida") from exc


@router.put("/imagen/{tipo}")
def subir_imagen(tipo: Literal["logo", "portada"], archivo: UploadFile = File(...),
                 user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    datos = archivo.file.read(MAX_IMAGEN + 1)
    if len(datos) > MAX_IMAGEN:
        raise HTTPException(status_code=413, detail="La imagen pesa demasiado (máximo 1 MB)")
    mime = _tipo_mime(datos)
    if not mime:
        raise HTTPException(status_code=400, detail="Solo se aceptan imágenes JPG, PNG o WEBP")
    try:
        datos, mime = _normalizar_imagen(datos, mime)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("REPLACE INTO imagenes (negocio_id, tipo, mime, datos) VALUES (%s, %s, %s, %s)",
                       (user.id_negocio, tipo, mime, datos))
        cursor.execute("SELECT slug FROM negocios WHERE id = %s", (user.id_negocio,))
        url = f"/publico/{cursor.fetchone()['slug']}/imagen/{tipo}?v={secrets.token_hex(16)}"
        cursor.execute(f"UPDATE negocios SET {tipo}_url = %s WHERE id = %s", (url, user.id_negocio))
        conexion.commit()
        return {"mensaje": "Imagen guardada", "url": url}
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Bloqueo MySQL al guardar imagen del negocio %s", user.id_negocio)
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        logger.exception("Error al guardar imagen del negocio %s", user.id_negocio)
        raise HTTPException(status_code=500, detail="No se pudo guardar la imagen") from exc
    finally:
        cerrar_recursos(cursor, conexion)


@router.delete("/imagen/{tipo}")
def quitar_imagen(tipo: Literal["logo", "portada"], user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM imagenes WHERE negocio_id = %s AND tipo = %s", (user.id_negocio, tipo))
        cursor.execute(f"UPDATE negocios SET {tipo}_url = NULL WHERE id = %s", (user.id_negocio,))
        conexion.commit()
        return {"mensaje": "Imagen eliminada"}
    except Exception as exc:
        revertir_transaccion(conexion, "routers/panel.py")
        if es_error_bloqueo_mysql(exc):
            logger.warning("Bloqueo MySQL al eliminar imagen del negocio %s", user.id_negocio)
            raise HTTPException(status_code=503, detail="La base de datos está ocupada. Intenta de nuevo.", headers={"Retry-After": "2"}) from exc
        logger.exception("Error al eliminar imagen del negocio %s", user.id_negocio)
        raise HTTPException(status_code=500, detail="No se pudo eliminar la imagen") from exc
    finally:
        cerrar_recursos(cursor, conexion)


# ─── Avisos push (notificaciones en el celular del dueño) ─────────────────────
@router.get("/push/clave")
def clave_push(user: TokenData = Depends(get_current_user)):
    """Llave pública que el navegador necesita para suscribirse."""
    _require_dueno(user)
    clave = push.clave_publica()
    if not clave:
        raise HTTPException(status_code=503, detail="Los avisos no están activados en el servidor")
    return {"clave": clave}


@router.post("/push/suscribir")
def suscribir_push(datos: SuscripcionPush, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        # Un endpoint es globalmente único. Nunca transferir su propiedad a otro tenant
        # por un INSERT duplicado; solo el usuario propietario puede renovar sus llaves.
        try:
            cursor.execute("""
                INSERT INTO push_suscripciones (negocio_id, usuario_id, endpoint, p256dh, auth)
                VALUES (%s, %s, %s, %s, %s)
            """, (user.id_negocio, user.id_usuario, datos.endpoint, datos.keys.p256dh, datos.keys.auth))
        except IntegrityError:
            cursor.execute(
                "SELECT negocio_id, usuario_id FROM push_suscripciones WHERE endpoint = %s FOR UPDATE",
                (datos.endpoint,)
            )
            existente = cursor.fetchone()
            if not existente or (existente["negocio_id"], existente["usuario_id"]) != (
                    user.id_negocio, user.id_usuario):
                revertir_transaccion(conexion, "routers/panel.py")
                raise HTTPException(status_code=409, detail="Ese dispositivo ya está vinculado a otra cuenta")
            cursor.execute(
                "UPDATE push_suscripciones SET p256dh = %s, auth = %s WHERE endpoint = %s "
                "AND negocio_id = %s AND usuario_id = %s",
                (datos.keys.p256dh, datos.keys.auth, datos.endpoint, user.id_negocio, user.id_usuario)
            )
        conexion.commit()
        return {"mensaje": "Dispositivo registrado", "configurado": push._configurado()}
    finally:
        cerrar_recursos(cursor, conexion)


@router.post("/push/probar")
@limiter.limit("3/minute")
def probar_push(request: Request, datos: EndpointPush, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    with conectar_bd() as db, db.cursor(dictionary=True) as cur:
        cur.execute("SELECT id, endpoint, p256dh, auth FROM push_suscripciones "
                    "WHERE negocio_id=%s AND usuario_id=%s AND endpoint=%s",
                    (user.id_negocio, user.id_usuario, datos.endpoint))
        sub = cur.fetchone()
    if not sub or sub["endpoint"] != datos.endpoint:
        raise HTTPException(404, "Sincroniza este dispositivo antes de probar.")
    if not push._configurado():
        raise HTTPException(503, "El servidor no tiene configurados los avisos.")
    try:
        res = push.webpush(
            subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
            data=json.dumps({"titulo": "Agenda Ya", "cuerpo": "Aviso de prueba en este dispositivo."}),
            requests_session=push._TransportePush(), vapid_private_key=os.getenv("VAPID_PRIVATE_KEY"),
            vapid_claims={"sub": push._asunto()}, ttl=60, timeout=8)
        estado = res.status_code
    except Exception as exc:
        estado = getattr(getattr(exc, "response", None), "status_code", None)
    if estado is None or not 200 <= estado < 300:
        logger.warning("Prueba push fallida negocio=%s estado=%s", user.id_negocio, estado)
        if estado in (404, 410):
            push._borrar_suscripciones([sub["id"]])
            raise HTTPException(410, "Suscripción vencida. Vuelve a activar los avisos.")
        raise HTTPException(502, "No pudimos confirmar la prueba de avisos.")
    return {"mensaje": "El proveedor aceptó la prueba. Comprueba si llegó a este dispositivo."}


@router.post("/push/desuscribir")
def desuscribir_push(datos: EndpointPush, user: TokenData = Depends(get_current_user)):
    _require_dueno(user)
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute(
            "DELETE FROM push_suscripciones WHERE endpoint = %s AND negocio_id = %s AND usuario_id = %s",
            (datos.endpoint, user.id_negocio, user.id_usuario)
        )
        conexion.commit()
        return {"mensaje": "Avisos desactivados"}
    finally:
        cerrar_recursos(cursor, conexion)