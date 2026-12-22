"""Límites de entrada para credenciales procesadas por bcrypt."""
import pytest
from pydantic import ValidationError

from models import CambioPassword, LoginRequest


def test_login_acepta_hasta_72_caracteres():
    datos = LoginRequest(email="persona@example.com", password="x" * 72)
    assert len(datos.password) == 72


def test_login_rechaza_password_mayor_a_72_caracteres():
    with pytest.raises(ValidationError):
        LoginRequest(email="persona@example.com", password="x" * 73)


def test_cambio_password_limita_password_actual():
    with pytest.raises(ValidationError):
        CambioPassword(password_actual="x" * 73, password_nueva="nueva123")


def test_cambio_password_rechaza_password_actual_vacia():
    with pytest.raises(ValidationError):
        CambioPassword(password_actual="", password_nueva="nueva123")


def test_cambio_password_acepta_limites_validos():
    datos = CambioPassword(password_actual="x" * 72, password_nueva="n" * 72)
    assert len(datos.password_actual) == 72
    assert len(datos.password_nueva) == 72


def test_cambio_password_rechaza_nueva_fuera_de_limite():
    with pytest.raises(ValidationError):
        CambioPassword(password_actual="actual", password_nueva="n" * 73)
