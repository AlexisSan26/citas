"""Horas civiles del negocio. Solo la comparación de instantes usa UTC."""
from datetime import datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator

CENTRO = "America/Mexico_City"
ZONAS = {
    CENTRO: "Centro · Ciudad de México, Veracruz y resto del centro",
    "America/Cancun": "Quintana Roo",
    "America/Hermosillo": "Sonora",
    "America/Mazatlan": "Pacífico · Sinaloa, Nayarit y Baja California Sur",
    "America/Bahia_Banderas": "Centro · Bahía de Banderas, Nayarit",
    "America/Merida": "Centro · Yucatán y Campeche",
    "America/Monterrey": "Centro · Monterrey y noreste sin horario estacional",
    "America/Chihuahua": "Centro · Chihuahua sin horario estacional",
    "America/Tijuana": "Baja California · Tijuana y Mexicali (estacional)",
    "America/Ciudad_Juarez": "Frontera · Ciudad Juárez y zona oeste (estacional)",
    "America/Ojinaga": "Frontera · Ojinaga y zona este de Chihuahua (estacional)",
    "America/Matamoros": "Frontera · Matamoros, Reynosa, Nuevo Laredo, Anáhuac, Acuña y Piedras Negras (estacional)",
}


def validar(nombre: str):
    if nombre not in ZONAS:
        raise ValueError("Elige una zona horaria de México.")
    return nombre


Zona = Annotated[str, AfterValidator(validar)]


def local(centro: datetime, zona: str):
    return centro.replace(tzinfo=ZoneInfo(CENTRO)).astimezone(ZoneInfo(zona)).replace(tzinfo=None)


def instante(hora: datetime, zona: str):
    return hora.replace(tzinfo=ZoneInfo(zona)).astimezone(timezone.utc)


def intervalo_valido(inicio: datetime, fin: datetime, zona: str):
    # En un hueco o una repetición fold=0 y fold=1 tienen offsets distintos.
    # En México no hay dos transiciones en la duración de una cita.
    reloj = ZoneInfo(zona)
    return len({hora.replace(tzinfo=reloj, fold=fold).utcoffset()
                for hora in (inicio, fin) for fold in (0, 1)}) == 1


def revisar(cita, zona):
    dia = datetime.combine(cita["fecha"], datetime.min.time())
    return not intervalo_valido(dia + cita["hora_inicio"], dia + cita["hora_fin"], zona)
