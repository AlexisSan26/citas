"""Logo y portada guardados en la base; se validan y normalizan como imágenes reales."""
import io
from PIL import Image

def _png(ancho=2, alto=2):
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), (30, 90, 160)).save(salida, format="PNG")
    return salida.getvalue()

PNG = _png()


def test_subir_ver_y_quitar_logo(client, negocio, dueno):
    r = client.put("/panel/imagen/logo", headers=dueno["headers"], files={"archivo": ("logo.png", PNG)})
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert client.get(f"/publico/{negocio['slug']}").json()["logo_url"] == url

    img = client.get(url)
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(img.content)) as imagen:
        assert imagen.format == "PNG"
        assert imagen.size == (2, 2)

    assert client.delete("/panel/imagen/logo", headers=dueno["headers"]).status_code == 200
    assert client.get(url).status_code == 404
    assert client.get(f"/publico/{negocio['slug']}").json()["logo_url"] is None


def test_rechaza_archivos_falsos_o_dimensiones_excesivas(client, dueno):
    def subir(datos):
        return client.put("/panel/imagen/logo", headers=dueno["headers"], files={"archivo": ("x.png", datos)})

    assert subir(b"<svg></svg>").status_code == 400
    assert subir(b"\x89PNG\r\n\x1a\n" + b"0" * 50).status_code == 400
    assert subir(_png(4097, 1)).status_code == 400
    assert subir(PNG + b"0" * (1024 * 1024)).status_code == 413
    assert client.put("/panel/imagen/logo", files={"archivo": ("x.png", PNG)}).status_code == 401
