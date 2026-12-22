from fastapi import HTTPException


def _require_admin(user):
    """Lanza 403 si el usuario no es el administrador."""
    if user.rol != "admin":
        raise HTTPException(status_code=403, detail="Acceso restringido al administrador")


def _require_dueno(user):
    """Lanza 403 si el usuario no es dueño de un negocio (el admin tampoco pasa)."""
    if user.rol != "dueno":
        raise HTTPException(status_code=403, detail="Acceso restringido al dueño del negocio")
