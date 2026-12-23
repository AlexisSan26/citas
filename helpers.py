from fastapi import Depends, HTTPException
from auth import get_current_user
from models import TokenData


def _require_admin(user: TokenData = Depends(get_current_user)):
    """Lanza 403 si el usuario no es el administrador."""
    if user.rol != "admin" or user.id_negocio is not None:
        raise HTTPException(status_code=403, detail="Acceso restringido al administrador")


def _require_dueno(user: TokenData = Depends(get_current_user)):
    """Lanza 403 si el usuario no es dueño de un negocio (el admin tampoco pasa)."""
    if user.rol != "dueno" or user.id_negocio is None:
        raise HTTPException(status_code=403, detail="Acceso restringido al dueño del negocio")
