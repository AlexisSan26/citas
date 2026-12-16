"""
Tests de la Fase 4 (paso 1): GET /publico/{slug}, los datos con los que se dibuja la página de citas.
"""
from datetime import date, timedelta


def test_info_publica(client, negocio):
    r = client.get(f"/publico/{negocio['slug']}")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["nombre"] == f"Negocio {negocio['slug']}" and d["slug"] == negocio["slug"]
    assert d["tema"] == "claro" and d["color_principal"] == "#b8891a"
    assert [s["nombre"] for s in d["servicios"]] == ["Corte", "Corte + barba"]
    assert d["servicios"][1]["precio"] == 220 and d["servicios"][1]["duracion_min"] == 60

    luis = next(p for p in d["prestadores"] if p["id"] == negocio["luis"])
    mario = next(p for p in d["prestadores"] if p["id"] == negocio["mario"])
    assert luis["servicio_ids"] == sorted([negocio["corte"], negocio["combo"]])
    assert mario["servicio_ids"] == [negocio["corte"]]
    assert all(0 <= d <= 6 for d in luis["dias"] + mario["dias"])


def test_info_no_expone_datos_internos(client, negocio):
    d = client.get(f"/publico/{negocio['slug']}").json()
    for llave in ("id", "negocio_id", "vence_el", "activo", "password_hash"):
        assert llave not in d, llave


def test_info_oculta_inactivos(client, negocio, sql):
    sql("UPDATE servicios SET activo = 0 WHERE id = %s", (negocio["combo"],))
    sql("UPDATE prestadores SET activo = 0 WHERE id = %s", (negocio["mario"],))
    d = client.get(f"/publico/{negocio['slug']}").json()
    assert [s["nombre"] for s in d["servicios"]] == ["Corte"]
    assert [p["nombre"] for p in d["prestadores"]] == ["Luis"]
    assert d["prestadores"][0]["servicio_ids"] == [negocio["corte"]]


def test_info_negocio_inexistente_inactivo_o_vencido_da_404(client, crear_negocio):
    inactivo = crear_negocio(activo=0)
    vencido = crear_negocio(vence_el=(date.today() - timedelta(days=3)).isoformat())
    assert client.get("/publico/no-existe-123").status_code == 404
    assert client.get(f"/publico/{inactivo['slug']}").status_code == 404
    assert client.get(f"/publico/{vencido['slug']}").status_code == 404
