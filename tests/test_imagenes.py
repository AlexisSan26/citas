"""Logo y portada guardados en la base."""
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


def test_subir_ver_y_quitar_logo(client, negocio, dueno):
    r = client.put("/panel/imagen/logo", headers=dueno["headers"], files={"archivo": ("logo", PNG)})
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert client.get(f"/publico/{negocio['slug']}").json()["logo_url"] == url

    img = client.get(url)
    assert img.status_code == 200 and img.content == PNG and img.headers["content-type"] == "image/png"

    assert client.delete("/panel/imagen/logo", headers=dueno["headers"]).status_code == 200
    assert client.get(url).status_code == 404
    assert client.get(f"/publico/{negocio['slug']}").json()["logo_url"] is None


def test_rechaza_lo_que_no_es_imagen_o_pesa_demasiado(client, dueno):
    def subir(datos):
        return client.put("/panel/imagen/logo", headers=dueno["headers"], files={"archivo": ("x.png", datos)})

    assert subir(b"<svg></svg>").status_code == 400
    assert subir(PNG + b"0" * (1024 * 1024)).status_code == 413
    assert client.put("/panel/imagen/logo", files={"archivo": ("x.png", PNG)}).status_code == 401