import re
from datetime import date, datetime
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


class CitaPanel(CitaNueva):
    """Cita que anota el dueño: el WhatsApp es opcional (cliente que llega sin cita)."""
    cliente_telefono: str = ""

    @field_validator("cliente_telefono")
    @classmethod
    def _limpiar_telefono(cls, v: str) -> str:
        return CitaNueva._limpiar_telefono(v) if v.strip() else ""


class Reprogramacion(BaseModel):
    fecha: date
    hora: HoraHHMM

# ─── Modelos del panel del dueño ──────────────────────────────────────────────
HoraHHMMSS = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d(:00)?$|^24:00(:00)?$")]
ColorHex = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class EstadoCita(BaseModel):
    estado: Literal["cancelada", "no_llego", "completada"]


class PrestadorDatos(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    activo: bool = True
    servicio_ids: list[int] = []


class ServicioDatos(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    precio: float = Field(ge=0, le=99999)
    duracion_min: int = Field(ge=5, le=480, multiple_of=5)
    activo: bool = True


class RangoHorario(BaseModel):
    dia_semana: int = Field(ge=0, le=6)  # 0 = lunes ... 6 = domingo
    hora_inicio: HoraHHMMSS
    hora_fin: HoraHHMMSS


class BloqueoNuevo(BaseModel):
    prestador_id: int = Field(gt=0)
    inicio: datetime
    fin: datetime
    motivo: str | None = Field(default=None, max_length=120)


class Apariencia(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    whatsapp: str | None = None
    plantilla: str = Field(default="clasica", pattern=r"^[a-z0-9_]{1,30}$")
    tema: Literal["claro", "oscuro"] = "claro"
    color_principal: ColorHex = "#b8891a"
    color_fondo: ColorHex = "#ffffff"
    mensaje_bienvenida: str | None = Field(default=None, max_length=255)
    instagram: str | None = Field(default=None, max_length=60)
    direccion: str | None = Field(default=None, max_length=200)

    @field_validator("whatsapp")
    @classmethod
    def _limpiar_whatsapp(cls, v: str | None) -> str | None:
        if not v:
            return None
        digitos = re.sub(r"\D", "", v)
        if len(digitos) == 10:
            digitos = "52" + digitos
        if len(digitos) != 12 or not digitos.startswith("52"):
            raise ValueError("El WhatsApp debe tener 10 dígitos")
        return digitos

