import re
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, Field, field_validator

Rol = Literal["admin", "dueno", "prestador"]


# ─── Modelos de Auth ──────────────────────────────────────────────────────────
class TokenData(BaseModel):
    id_negocio: int | None = None  # None = administrador (Alexis), no pertenece a un negocio
    id_usuario: int
    rol: str = "dueno"


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=150)
    password: str = Field(min_length=1, max_length=72)


class CambioPassword(BaseModel):
    password_actual: str
    password_nueva: str = Field(min_length=6, max_length=72)



# ─── Modelos de citas (página pública) ────────────────────────────────────────
HoraHHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]  # "17:30"


class CitaNueva(BaseModel):
    prestador_id: int = Field(gt=0)
    servicio_id: int = Field(gt=0)
    fecha: date
    hora: HoraHHMM
    cliente_nombre: str = Field(min_length=2, max_length=80)
    cliente_telefono: str

    @field_validator("cliente_nombre")
    @classmethod
    def _limpiar_nombre(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Escribe tu nombre")
        return v

    @field_validator("cliente_telefono")
    @classmethod
    def _limpiar_telefono(cls, v: str) -> str:
        digitos = re.sub(r"\D", "", v)
        if len(digitos) == 12 and digitos.startswith("52"):
            digitos = digitos[2:]
        if len(digitos) != 10:
            raise ValueError("El WhatsApp debe tener 10 dígitos")
        return digitos


class Reprogramacion(BaseModel):
    fecha: date
    hora: HoraHHMM