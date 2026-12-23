import pytest
from pydantic import ValidationError

from models import ServicioDatos, ServicioExtraDatos, ServicioVarianteDatos


@pytest.mark.parametrize("modelo", [ServicioDatos, ServicioExtraDatos, ServicioVarianteDatos])
def test_nombre_catalogo_valida_despues_de_quitar_espacios(modelo):
    with pytest.raises(ValidationError):
        modelo(nombre=" \t ", precio=0, duracion_min=30)
    assert modelo(nombre="  Corte clásico ", precio=0, duracion_min=30).nombre == "Corte clásico"
