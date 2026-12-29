"""Periodos mensuales del negocio. Los cobros se concilian fuera de la aplicación."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from contactos import VENTAS

OFERTA = "2026-12-29"
CONDICIONES = "2026-12-29-borrador"
FUNDADOR = 169
PRECIOS = {"solo": 199, "equipo": 279, "barberia": 379}


def sumar_meses(fecha, meses):
    anio, mes = divmod(fecha.year * 12 + fecha.month - 1 + meses, 12)
    return date(anio, mes + 1, min(fecha.day, monthrange(anio, mes + 1)[1]))


CUPOS = {"solo": 1, "equipo": 3, "barberia": 5}
NOMBRES = {"solo": "Solo", "equipo": "Equipo", "barberia": "Negocio"}


def niveles(cursor, negocio_id, hoy):
    """Un abono posterior puede adelantar una mejora o sustituir un cambio futuro."""
    cursor.execute("""
        SELECT nivel, aplica_el FROM cobros WHERE negocio_id=%s
        AND id >= COALESCE((SELECT MAX(id) FROM cobros WHERE negocio_id=%s AND aplica_el<=%s), 0)
        ORDER BY id DESC
    """, (negocio_id, negocio_id, hoy))
    vigente, pendientes = "barberia", []
    for fila in cursor.fetchall():
        if fila["aplica_el"] <= hoy:
            vigente = fila["nivel"]
            break
        if not pendientes or fila["aplica_el"] < pendientes[-1]["aplica_el"]:
            pendientes.append(fila)
    return vigente, pendientes[::-1]


def activos(cursor, negocio_id):
    cursor.execute("SELECT COUNT(*) AS total FROM prestadores WHERE negocio_id=%s AND activo=1", (negocio_id,))
    return cursor.fetchone()["total"]


def verificar_alta(cursor, negocio_id, hoy, prestador_id=None):
    cursor.execute("SELECT id FROM negocios WHERE id=%s FOR UPDATE", (negocio_id,))
    if not cursor.fetchone():
        raise HTTPException(404, "Negocio no encontrado")
    if prestador_id:
        cursor.execute("SELECT activo FROM prestadores WHERE negocio_id=%s AND id=%s FOR UPDATE",
                       (negocio_id, prestador_id))
        fila = cursor.fetchone()
        if not fila or fila["activo"]:
            return  # Una edición sin reactivar no consume otro lugar.
    nivel, pendientes = niveles(cursor, negocio_id, hoy)
    total = activos(cursor, negocio_id)
    if total >= CUPOS[nivel]:
        raise HTTPException(409, f"El plan {NOMBRES[nivel]} admite hasta {CUPOS[nivel]} profesionales activos.")
    for cambio in pendientes:
        if total >= CUPOS[cambio["nivel"]]:
            raise HTTPException(409, f"Esta alta excedería el cupo contratado para el {cambio['aplica_el']}. "
                                     "Revisa el cambio de plan antes de activar a otra persona.")


def fundador_disponible(cursor):
    cursor.execute("SELECT COUNT(*) AS total FROM fundadores")
    return cursor.fetchone()["total"] < 10


def fin_descuento(negocio, hoy):
    if not negocio.get("fundador_desde") or negocio["perdido"]:
        return None
    if negocio["vence_el"] and (hoy - negocio["vence_el"]).days > 15:
        return None
    return sumar_meses(negocio["fundador_desde"], 12)


def inicio_nivel(cursor, negocio_id, nivel, hoy, desde):
    actual, pendientes = niveles(cursor, negocio_id, hoy)
    if activos(cursor, negocio_id) > CUPOS[nivel]:
        raise HTTPException(409, f"Reduce el equipo a {CUPOS[nivel]} profesionales activos antes del cambio.")
    if CUPOS[nivel] >= CUPOS[actual]:
        return hoy
    if pendientes and pendientes[-1]["nivel"] == nivel:
        return pendientes[-1]["aplica_el"]
    return desde


class Mensualidades(BaseModel):
    fundador: bool = Field(default=False, strict=True)
    nivel: Literal["solo", "equipo", "barberia"]
    meses: int = Field(strict=True, ge=1, le=65535)


class Cobro(Mensualidades):
    referencia: str = Field(min_length=1, max_length=100)
    importe: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    confirmado: Literal[True]
    metodo: Literal["transferencia", "mercado_pago"]
    oferta_version: str = Field(max_length=32)
    folio_aceptacion: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    aplica_el: date
    desde: date
    hasta: date

    @field_validator("referencia", mode="before")
    @classmethod
    def normalizar(cls, valor):
        return valor.strip().upper() if isinstance(valor, str) else valor


def negocio_para_cobro(cursor, negocio_id):
    cursor.execute("""
        SELECT n.id, n.plan, n.vence_el, f.desde AS fundador_desde, f.perdido
        FROM negocios n LEFT JOIN fundadores f ON f.negocio_id=n.id WHERE n.id=%s FOR UPDATE
    """, (negocio_id,))
    negocio = cursor.fetchone()
    if not negocio:
        raise HTTPException(404, "Negocio no encontrado")
    if negocio["plan"] == "invitacion":
        raise HTTPException(409, "El dueño aún no ha aceptado la invitación.")
    return negocio


def meses_disponibles(cursor, negocio_id):
    # Los meses cortos pueden adelantar unos días la siguiente fecha de pago.
    cursor.execute("SELECT COALESCE(SUM(meses),0) AS meses FROM cobros WHERE negocio_id=%s", (negocio_id,))
    return max(0, 12 - int(cursor.fetchone()["meses"]))


def cotizar(cursor, negocio, datos, hoy):
    vence = negocio["vence_el"]
    vigente = vence and vence >= hoy
    desde = vence + timedelta(days=1) if vigente else hoy
    hasta = sumar_meses(vence, datos.meses) if vigente else sumar_meses(hoy, datos.meses) - timedelta(days=1)
    aplica = inicio_nivel(cursor, negocio["id"], datos.nivel, hoy, desde)
    fin = fin_descuento(negocio, hoy)
    if datos.fundador:
        cursor.execute("SELECT id FROM cobros WHERE negocio_id=%s LIMIT 1", (negocio["id"],))
        if cursor.fetchone() or datos.nivel != "solo" or not fundador_disponible(cursor):
            raise HTTPException(409, "Fundador requiere primer cobro, plan Solo y un lugar disponible.")
        fin = sumar_meses(hoy, 12)
    importe = PRECIOS[datos.nivel] * datos.meses
    if fin and datos.nivel == "solo":
        # Un pago adelantado puede incluir meses dentro y fuera de la promoción.
        limite = min(meses_disponibles(cursor, negocio["id"]), datos.meses)
        importe -= (PRECIOS["solo"] - FUNDADOR) * sum(sumar_meses(desde, i) < fin for i in range(limite))
    return {"oferta_version": OFERTA, "desde": desde, "hasta": hasta, "importe": importe, "aplica_el": aplica}


def faltan_condiciones(cursor, negocio, usuario=None):
    if CONDICIONES.endswith("-borrador"):
        return False
    cursor.execute("""SELECT 1 FROM usuarios u JOIN condiciones_usuario c ON c.usuario_id=u.id
        WHERE u.negocio_id=%s AND u.rol='dueno' AND u.activo=1 AND c.version=%s
        AND c.accion='aceptacion' AND (%s IS NULL OR u.id=%s) LIMIT 1""", (negocio, CONDICIONES, usuario, usuario))
    return not cursor.fetchone()


def registrar_cobro(cursor, negocio, datos, operador, hoy):
    if faltan_condiciones(cursor, negocio["id"]):
        raise HTTPException(409, "Falta la aceptación del dueño de las condiciones actuales en su panel.")
    cursor.execute("SELECT id FROM cobros WHERE referencia=%s", (datos.referencia,))
    if cursor.fetchone():
        raise HTTPException(409, "La referencia ya está registrada. Consulta los recibos.")
    resumen = cotizar(cursor, negocio, datos, hoy)
    if any(getattr(datos, k) != v for k, v in resumen.items()):
        raise HTTPException(409, "El periodo o importe no coincide. Revisa el cobro otra vez.")
    cursor.execute("""
        INSERT INTO cobros (negocio_id, referencia, importe, nivel, meses, desde, hasta, fecha_pago, operador_id, aplica_el,
                            metodo, oferta_version, folio_aceptacion, verificado_utc)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP())
    """, (negocio["id"], datos.referencia, datos.importe, datos.nivel, datos.meses,
          datos.desde, datos.hasta, hoy, operador, datos.aplica_el, datos.metodo, OFERTA, datos.folio_aceptacion))
    recibo = cursor.lastrowid
    if datos.fundador:
        # La clave primaria arbitra asignaciones concurrentes. Un lugar nunca se borra.
        cursor.execute("SELECT COALESCE(MAX(lugar),0)+1 AS lugar FROM fundadores")
        lugar = cursor.fetchone()["lugar"]
        if lugar > 10:
            raise HTTPException(409, "Se agotaron los lugares de fundador.")
        cursor.execute("INSERT INTO fundadores (lugar, negocio_id, desde) VALUES (%s,%s,%s)",
                       (lugar, negocio["id"], hoy))
    elif negocio["fundador_desde"] and (datos.nivel != "solo" or not fin_descuento(negocio, hoy)):
        cursor.execute("UPDATE fundadores SET perdido=1 WHERE negocio_id=%s", (negocio["id"],))
    cursor.execute("UPDATE negocios SET plan='pagado', vence_el=%s WHERE id=%s", (datos.hasta, negocio["id"]))
    return {"leyenda": "Recibo interno. No es CFDI.", "recibo": recibo, "referencia": datos.referencia, **resumen}


def ficha(cursor, negocio_id, hoy, usuario):
    cursor.execute("""
        SELECT n.plan, n.vence_el, f.desde AS fundador_desde, f.perdido
        FROM negocios n LEFT JOIN fundadores f ON f.negocio_id=n.id WHERE n.id=%s
    """, (negocio_id,))
    negocio = cursor.fetchone()
    nivel, cambios = niveles(cursor, negocio_id, hoy)
    renovar = cambios[-1]["nivel"] if cambios else nivel
    vence = negocio["vence_el"]
    dias = (vence - hoy).days if vence else None
    inicio = vence + timedelta(days=1) if vence and vence >= hoy else hoy
    fin = fin_descuento(negocio, hoy)
    descuento = fin and renovar == "solo" and inicio < fin and meses_disponibles(cursor, negocio_id)
    return {
        "plan": negocio["plan"], "nivel": NOMBRES[nivel], "cupo": CUPOS[nivel],
        "condiciones_pendientes": CONDICIONES if faltan_condiciones(cursor, negocio_id, usuario) else None,
        "whatsapp_ventas": VENTAS, "renovar": NOMBRES[renovar], "mensualidad": FUNDADOR if descuento else PRECIOS[renovar],
        "cambios": [{"fecha": c["aplica_el"], "nivel": NOMBRES[c["nivel"]]} for c in cambios],
        "hoy": hoy, "vence_el": vence, "dias": dias,
        "avisar": dias in (7, 3, 1) or (dias is not None and dias <= 0),
    }
