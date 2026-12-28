import re
from datetime import date, datetime
from urllib.parse import urlparse
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator, model_validator

from disponibilidad import TZ_MX

Rol = Literal["admin", "dueno", "prestador"]


# ─── Modelos de Auth ──────────────────────────────────────────────────────────
class TokenData(BaseModel):
    desde_admin: bool = Field(False, exclude=True)
    id_negocio: int | None = None  # None = administrador (Alexis), no pertenece a un negocio
    id_usuario: int
    rol: Rol
    token_version: int
    plan_vencido: bool = Field(False, exclude=True)
    sesion: str | None = Field(None, exclude=True)
    expira: int | None = Field(None, exclude=True)


def validar_password_bcrypt(valor: str) -> str:
    if "\x00" in valor or len(valor.encode("utf-8")) > 72:
        raise ValueError("La contraseña admite hasta 72 bytes UTF-8 y no permite caracteres nulos")
    return valor


PasswordActual = Annotated[str, Field(min_length=1, max_length=72), AfterValidator(validar_password_bcrypt)]
PasswordNueva = Annotated[str, Field(min_length=8, max_length=72), AfterValidator(validar_password_bcrypt)]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=150)
    password: PasswordActual
    codigo: str = Field(default="", max_length=32)


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)


class CambioPassword(BaseModel):
    password_actual: PasswordActual
    password_nueva: PasswordNueva



# ─── Modelos de citas (página pública) ────────────────────────────────────────
HoraHHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]  # "17:30"


class CotizarServicio(BaseModel):
    prestador_id: int = Field(gt=0)
    servicio_id: int = Field(gt=0)
    extras_ids: list[int] = Field(default_factory=list, max_length=20)


NombreCatalogo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ServicioVarianteDatos(BaseModel):
    confirmar_afectadas: str | None = Field(None, max_length=64)
    nombre: NombreCatalogo
    precio: float = Field(ge=0, le=99999)
    duracion_min: int = Field(ge=5, le=480, multiple_of=5)
    activo: bool = True


class ServicioExtraDatos(BaseModel):
    nombre: NombreCatalogo
    precio: float = Field(ge=0, le=99999)
    duracion_min: int = Field(ge=0, le=480, multiple_of=5)
    activo: bool = True


class CitaNueva(BaseModel):
    prestador_id: int = Field(gt=0)
    servicio_id: int = Field(gt=0)
    cotizacion_token: str | None = Field(default=None, max_length=8192)
    fecha: date
    hora: HoraHHMM
    cliente_nombre: str = Field(min_length=2, max_length=80)
    cliente_telefono: str = Field(max_length=32)
    campo_extra: str = Field(default="", max_length=200)   # campo trampa: una persona lo deja vacío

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


IdIntento = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ConsultaIntento(BaseModel):
    intento_id: IdIntento


class ReservaPublica(CitaNueva):
    turnstile: str | None = Field(default=None, max_length=2048)
    intento_id: IdIntento | None = None  # clientes anteriores sin recuperación


class CitaPanel(CitaNueva):
    """Cita que anota el dueño: el WhatsApp es opcional (cliente que llega sin cita)."""
    cliente_telefono: str = Field(default="", max_length=32)

    @field_validator("cliente_telefono")
    @classmethod
    def _limpiar_telefono(cls, v: str) -> str:
        return CitaNueva._limpiar_telefono(v) if v.strip() else ""


class CorreccionTelefono(BaseModel):
    token_actual: str = Field(pattern=r"^[a-f0-9]{32}$")
    telefono: str = Field(pattern=r"^[0-9]{10}$")


class Reprogramacion(BaseModel):
    version_esperada: int | None = Field(None, ge=0)
    confirmar_hoy: bool = False
    fecha: date
    hora: HoraHHMM

# ─── Modelos del panel del dueño ──────────────────────────────────────────────
HoraHHMMSS = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d(:00)?$|^24:00(:00)?$")]
ColorHex = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class EstadoCita(BaseModel):
    estado: Literal["cancelada", "no_llego", "completada"]


class PrestadorDatos(BaseModel):
    confirmar_afectadas: str | None = Field(None, max_length=64)
    nombre: str = Field(min_length=1, max_length=80)
    activo: bool = True
    servicio_ids: list[int] = []


class ServicioDatos(BaseModel):
    confirmar_afectadas: str | None = Field(None, max_length=64)
    nombre: NombreCatalogo
    precio: float = Field(ge=0, le=99999)
    duracion_min: int = Field(ge=5, le=480, multiple_of=5)
    activo: bool = True


class RangoHorario(BaseModel):
    dia_semana: int = Field(ge=0, le=6)  # 0 = lunes ... 6 = domingo
    hora_inicio: HoraHHMMSS
    hora_fin: HoraHHMMSS


class CambioHorario(BaseModel):
    rangos: list[RangoHorario]
    version_esperada: list[RangoHorario] = Field(max_length=50)


class BloqueoNuevo(BaseModel):
    """Sin zona se usa la hora local (UTC−06). Con zona se convierte al mismo horario."""
    prestador_id: int = Field(gt=0)
    inicio: datetime
    fin: datetime
    motivo: str | None = Field(default=None, max_length=120)

    @field_validator("inicio", "fin")
    @classmethod
    def hora_local(cls, valor: datetime) -> datetime:
        if valor.tzinfo is None:
            return valor
        try:
            return valor.astimezone(TZ_MX).replace(tzinfo=None)
        except OverflowError as exc:
            raise ValueError("Fecha fuera de rango") from exc


class TelefonoBloqueado(BaseModel):
    telefono: str = Field(max_length=32)
    motivo: str | None = Field(default=None, max_length=120)

    @field_validator("telefono")
    @classmethod
    def _limpiar_telefono(cls, v: str) -> str:
        return CitaNueva._limpiar_telefono(v)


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


class ClavesPush(BaseModel):
    p256dh: str = Field(min_length=20, max_length=255)
    auth: str = Field(min_length=10, max_length=100)


# Servicios de avisos de los navegadores. Se acepta solo https y solo estos dominios: el servidor
# hace un POST a esa dirección, así un dueño no puede apuntarlo a una dirección interna.
_PUSH_DOMINIOS = (".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")


def validar_endpoint_push(valor: str) -> str:
    if "\\" in valor or "#" in valor or any(ord(c) <= 32 or ord(c) == 127 for c in valor):
        raise ValueError("Dirección de avisos no válida")
    partes = urlparse(valor)
    host = partes.hostname or ""
    if (partes.scheme != "https" or partes.username is not None or partes.port not in (None, 443)
            or not re.fullmatch(r"[a-z0-9.-]+", host)
            or not (host == "fcm.googleapis.com" or host.endswith(_PUSH_DOMINIOS))):
        raise ValueError("Dirección de avisos no válida")
    return valor


class SuscripcionPush(BaseModel):
    endpoint: str = Field(min_length=20, max_length=500)
    keys: ClavesPush

    @field_validator("endpoint")
    @classmethod
    def _endpoint_permitido(cls, v: str) -> str:
        return validar_endpoint_push(v)


class EndpointPush(BaseModel):
    endpoint: str = Field(min_length=1, max_length=500)


# ─── Modelos del superadmin ───────────────────────────────────────────────────
# Rutas del sitio: ningún negocio puede usarlas como dirección.
# Debe coincidir con SLUGS_RESERVADOS (web/js/cita.js) y RESERVADOS (functions/[slug].js).
SLUGS_RESERVADOS = {"panel", "negocio", "cita", "index", "admin", "api", "css", "js", "static", "assets", "privacidad",
    "cuenta", "vendor", "icons", "www", "agenda", "citas", "caja", "paginas", "mail", "app"}


class NegocioNuevo(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=60)
    tipo: Literal["barberia", "unas", "otro"] = "barberia"
    whatsapp: str | None = None
    repetir_whatsapp: str | None = Field(None, max_length=32)
    email: str = Field(min_length=5, max_length=150)
    password: PasswordNueva
    vence_el: date | None = None

    @field_validator("nombre")
    @classmethod
    def _limpiar_nombre(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Escribe el nombre del negocio")
        return v

    @field_validator("slug")
    @classmethod
    def _validar_slug(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", v):
            raise ValueError("La dirección solo lleva letras sin acentos, números y guiones (ej. el-filo)")
        if v in SLUGS_RESERVADOS:
            raise ValueError("Esa dirección está reservada por el sistema")
        return v

    @field_validator("email")
    @classmethod
    def _limpiar_email(cls, v: str) -> str:
        v = v.strip().lower()   # el login compara en minúsculas
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Escribe un correo válido")
        return v

    @model_validator(mode="after")
    def confirmar_contacto(self):
        if self.whatsapp != self.repetir_whatsapp:
            raise ValueError("Los números de WhatsApp no coinciden")
        return self

    @field_validator("whatsapp", "repetir_whatsapp")
    @classmethod
    def _limpiar_whatsapp(cls, v: str | None) -> str | None:
        return Apariencia._limpiar_whatsapp(v)


class NegocioActivo(BaseModel):
    activo: bool


class NegocioVence(BaseModel):
    vence_el: date | None = None   # None = sin fecha de vencimiento


class PasswordDueno(BaseModel):
    password: PasswordNueva