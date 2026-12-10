from typing import Literal
from pydantic import BaseModel, Field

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