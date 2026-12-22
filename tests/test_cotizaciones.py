import pytest

from cotizaciones import CotizacionInvalida, crear_cotizacion, leer_cotizacion


def test_cotizacion_firmada_conserva_payload(monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "s" * 48)
    datos = {"negocio_id": 7, "servicio_id": 12, "extras": [3, 5],
             "precio_total": "225.00", "duracion_min": 45}
    token = crear_cotizacion(datos)
    leida = leer_cotizacion(token)
    assert {k: v for k, v in leida.items() if k != "exp"} == datos
    assert leida["exp"] > 0


def test_cotizacion_rechaza_manipulacion(monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "s" * 48)
    token = crear_cotizacion({"negocio_id": 7, "precio_total": "100.00"})
    cuerpo, firma = token.split(".")
    alterado = cuerpo[:-1] + ("A" if cuerpo[-1] != "A" else "B")
    with pytest.raises(CotizacionInvalida):
        leer_cotizacion(alterado + "." + firma)


def test_cotizacion_rechaza_secreto_ausente(monkeypatch):
    monkeypatch.delenv("COTIZACION_SECRET", raising=False)
    with pytest.raises(CotizacionInvalida):
        crear_cotizacion({"negocio_id": 1})


def test_cotizacion_rechaza_token_vencido(monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "s" * 48)
    token = crear_cotizacion({"negocio_id": 1}, ttl_segundos=1)
    cuerpo, firma = token.split(".")
    import cotizaciones
    monkeypatch.setattr(cotizaciones.time, "time", lambda: 9999999999)
    with pytest.raises(CotizacionInvalida):
        leer_cotizacion(cuerpo + "." + firma)
