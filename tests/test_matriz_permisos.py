"""Matriz dinámica mínima: ninguna ruta privada debe quedar sin autenticación."""
from fastapi.routing import APIRoute


def _dependencias_recursivas(dependant):
    for dependencia in dependant.dependencies:
        yield dependencia.call
        yield from _dependencias_recursivas(dependencia)


def test_todas_las_rutas_privadas_exigen_usuario_autenticado(app):
    from auth import get_current_user

    prefijos_privados = ("/panel", "/admin", "/yo")
    rutas = [
        ruta for ruta in app.routes
        if isinstance(ruta, APIRoute)
        and ruta.path.startswith(prefijos_privados)
        and ruta.include_in_schema
    ]

    assert rutas, "La matriz no encontró rutas privadas; revisar prefijos y registro de routers"

    sin_autenticacion = []
    for ruta in rutas:
        if get_current_user not in set(_dependencias_recursivas(ruta.dependant)):
            metodos = ",".join(sorted(ruta.methods or []))
            sin_autenticacion.append(f"{metodos} {ruta.path}")

    assert not sin_autenticacion, (
        "Se encontraron rutas privadas sin get_current_user: "
        + "; ".join(sin_autenticacion)
    )


def test_rechazo_http_en_cada_operacion_privada(app, client, monkeypatch):
    """Sin sesión y con ambos roles no permitidos, incluso antes de validar el cuerpo."""
    import re

    from auth import get_current_user
    from models import TokenData

    cubiertas = set()
    for ruta in app.routes:
        if not isinstance(ruta, APIRoute) or not ruta.path.startswith(("/admin/", "/panel/", "/yo")):
            continue
        prefijo = ruta.path.split("/")[1]
        path = re.sub(r"\{[^}]+\}", "1", ruta.path).replace("/imagen/1", "/imagen/logo")
        for metodo in ruta.methods:
            r = client.request(metodo, path)
            assert r.status_code == 401, (metodo, ruta.path)
            assert r.headers["cache-control"] == "no-store, private"
            cubiertas.add(prefijo)
            for rol in {"admin": ("dueno", "prestador"), "panel": ("admin", "prestador"), "yo": ()}[prefijo]:
                usuario = TokenData(rol=rol, id_usuario=1, id_negocio=None if rol == "admin" else 1, token_version=0)
                with monkeypatch.context() as m:
                    m.setitem(app.dependency_overrides, get_current_user, lambda: usuario)
                    denegada = client.request(metodo, path)
                    assert denegada.status_code == 403, (metodo, ruta.path, rol)
    assert cubiertas == {"admin", "panel", "yo"}
