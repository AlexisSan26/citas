import threading
from cachetools import TTLCache
from fastapi import HTTPException


# ─── SEGURIDAD: Cache de autenticación ───────────────────────────────────────
# Clave: "{id_negocio}:{id_usuario}:{token_version}" (id_negocio = 0 para el admin)
_auth_cache = TTLCache(maxsize=500, ttl=300)
_cache_lock = threading.Lock()


def _invalidar_cache_negocio(id_negocio: int):
    """Borra del cache todos los tokens de usuarios de un negocio."""
    with _cache_lock:
        claves_a_borrar = [k for k in _auth_cache.keys() if k.startswith(f"{id_negocio}:")]
        for k in claves_a_borrar:
            del _auth_cache[k]


def _require_admin(user):
    """Lanza 403 si el usuario no es el administrador."""
    if user.rol != "admin":
        raise HTTPException(status_code=403, detail="Acceso restringido al administrador")


def _require_dueno(user):
    """Lanza 403 si el usuario no es dueño de un negocio (el admin tampoco pasa)."""
    if user.rol != "dueno":
        raise HTTPException(status_code=403, detail="Acceso restringido al dueño del negocio")
