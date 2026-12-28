"""Periodos mensuales del negocio. Los cobros se concilian fuera de la aplicación."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

PRECIOS = {"solo": 179, "equipo": 249, "barberia": 349}


def sumar_meses(fecha, meses):
    anio, mes = divmod(fecha.year * 12 + fecha.month - 1 + meses, 12)
    return date(anio, mes + 1, min(fecha.day, monthrange(anio, mes + 1)[1]))


class Mensualidades(BaseModel):
    nivel: Literal["solo", "equipo", "barberia"]
    meses: int = Field(strict=True, ge=1, le=65535)


class Cobro(Mensualidades):
    referencia: str = Field(min_length=1, max_length=100)
    importe: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    confirmado: Literal[True]
    desde: date
    hasta: date

    @field_validator("referencia", mode="before")
    @classmethod
    def normalizar(cls, valor):
        return valor.strip().upper() if isinstance(valor, str) else valor


def negocio_para_cobro(cursor, negocio_id):
    cursor.execute("SELECT id, plan, vence_el FROM negocios WHERE id=%s FOR UPDATE", (negocio_id,))
    negocio = cursor.fetchone()
    if not negocio:
        raise HTTPException(404, "Negocio no encontrado")
    if negocio["plan"] == "invitacion":
        raise HTTPException(409, "El dueño aún no ha aceptado la invitación.")
    return negocio


def cotizar(cursor, negocio, datos, hoy):
    vence = negocio["vence_el"]
    vigente = vence and vence >= hoy
    desde = vence + timedelta(days=1) if vigente else hoy
    hasta = sumar_meses(vence, datos.meses) if vigente else sumar_meses(hoy, datos.meses) - timedelta(days=1)
    importe = PRECIOS[datos.nivel] * datos.meses
    return {"desde": desde, "hasta": hasta, "importe": importe}


def registrar_cobro(cursor, negocio, datos, operador, hoy):
    cursor.execute("SELECT id FROM cobros WHERE referencia=%s", (datos.referencia,))
    if cursor.fetchone():
        raise HTTPException(409, "La referencia ya está registrada. Consulta los recibos.")
    resumen = cotizar(cursor, negocio, datos, hoy)
    if any(getattr(datos, k) != v for k, v in resumen.items()):
        raise HTTPException(409, "El periodo o importe no coincide. Revisa el cobro otra vez.")
    cursor.execute("""
        INSERT INTO cobros (negocio_id, referencia, importe, nivel, meses, desde, hasta, fecha_pago, operador_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (negocio["id"], datos.referencia, datos.importe, datos.nivel, datos.meses,
          datos.desde, datos.hasta, hoy, operador))
    recibo = cursor.lastrowid
    cursor.execute("UPDATE negocios SET plan='pagado', vence_el=%s WHERE id=%s", (datos.hasta, negocio["id"]))
    return {"recibo": recibo, "referencia": datos.referencia, **resumen}
