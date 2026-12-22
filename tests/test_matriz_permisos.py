"""Matriz dinámica mínima: ninguna ruta privada debe quedar sin autenticación."""
from fastapi.routing import APIRoute
from auth import get_current_user


def _dependencias_recursivas(dependant):
    for dependencia in dependant.dependencies:
        yield dependencia.call
        yield from _dependencias_recursivas(dependencia)


def test_todas_las_rutas_privadas_exigen_usuario_autenticado(app):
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
