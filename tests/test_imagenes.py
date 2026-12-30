"""Logo y portada guardados en la base; se validan y normalizan como imágenes reales."""
import io
from PIL import Image

def _png(ancho=2, alto=2, color=(30, 90, 160)):
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), color).save(salida, format="PNG")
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

def test_imagenes_aisladas_entre_negocios(client, negocio, dueno, crear_negocio, crear_usuario):
    otro = crear_negocio()
    otro_dueno = crear_usuario(otro["id"])
    imagen_otro = _png(color=(180, 40, 40))

    subida = client.put(
        "/panel/imagen/logo",
        headers=otro_dueno["headers"],
        files={"archivo": ("logo.png", imagen_otro)},
    )
    assert subida.status_code == 200, subida.text

    assert client.get(f"/publico/{negocio['slug']}/imagen/logo").status_code == 404
    respuesta_otro = client.get(f"/publico/{otro['slug']}/imagen/logo")
    assert respuesta_otro.status_code == 200
    with Image.open(io.BytesIO(respuesta_otro.content)) as imagen:
        assert imagen.getpixel((0, 0)) == (180, 40, 40)

    # El dueño del primer negocio solo puede borrar sus propias imágenes.
    borrado = client.delete("/panel/imagen/logo", headers=dueno["headers"])
    assert borrado.status_code == 200
    imagen_persistente = client.get(f"/publico/{otro['slug']}/imagen/logo")
    with Image.open(io.BytesIO(imagen_persistente.content)) as imagen:
        assert imagen.getpixel((0, 0)) == (180, 40, 40)


def test_subir_y_quitar_imagen_revierten_si_falla_commit(
        client, negocio, dueno, sql, monkeypatch):
    import routers.panel as panel

    conectar_real = panel.conectar_bd
    rollbacks = []

    class ConexionFallaCommit:
        def __init__(self):
            self.real = conectar_real()

        def cursor(self, *args, **kwargs):
            return self.real.cursor(*args, **kwargs)

        def commit(self):
            raise RuntimeError("fallo inducido antes del commit")

        def rollback(self):
            rollbacks.append(True)
            return self.real.rollback()

        def close(self):
            return self.real.close()

    with monkeypatch.context() as m:
        m.setattr(panel, "conectar_bd", ConexionFallaCommit)
        subida = client.put(
            "/panel/imagen/logo",
            headers=dueno["headers"],
            files={"archivo": ("logo.png", PNG)},
        )
    assert subida.status_code == 500
    assert rollbacks
    assert sql(
        "SELECT negocio_id FROM imagenes WHERE negocio_id = %s AND tipo = 'logo'",
        (negocio["id"],), uno=True,
    ) is None
    assert sql(
        "SELECT logo_url FROM negocios WHERE id = %s",
        (negocio["id"],), uno=True,
    )["logo_url"] is None

    subida = client.put(
        "/panel/imagen/logo",
        headers=dueno["headers"],
        files={"archivo": ("logo.png", PNG)},
    )
    assert subida.status_code == 200, subida.text
    url_anterior = subida.json()["url"]

    rollbacks.clear()
    with monkeypatch.context() as m:
        m.setattr(panel, "conectar_bd", ConexionFallaCommit)
        borrado = client.delete("/panel/imagen/logo", headers=dueno["headers"])
    assert borrado.status_code == 500
    assert rollbacks
    assert sql(
        "SELECT negocio_id FROM imagenes WHERE negocio_id = %s AND tipo = 'logo'",
        (negocio["id"],), uno=True,
    ) is not None
    assert sql(
        "SELECT logo_url FROM negocios WHERE id = %s",
        (negocio["id"],), uno=True,
    )["logo_url"] == url_anterior

def test_bloqueos_mysql_al_subir_y_quitar_imagen_responden_503(
        client, dueno, monkeypatch):
    import mysql.connector
    import routers.panel as panel

    conectar_real = panel.conectar_bd
    rollbacks = []

    class ConexionDeadlockCommit:
        def __init__(self):
            self.real = conectar_real()

        def cursor(self, *args, **kwargs):
            return self.real.cursor(*args, **kwargs)

        def commit(self):
            raise mysql.connector.Error(errno=1213, msg="Deadlock found")

        def rollback(self):
            rollbacks.append(True)
            return self.real.rollback()

        def close(self):
            return self.real.close()

    with monkeypatch.context() as m:
        m.setattr(panel, "conectar_bd", ConexionDeadlockCommit)
        subida = client.put(
            "/panel/imagen/logo",
            headers=dueno["headers"],
            files={"archivo": ("logo.png", PNG)},
        )
    assert subida.status_code == 503
    assert subida.headers.get("retry-after") == "2"
    assert rollbacks

    subida_real = client.put(
        "/panel/imagen/logo",
        headers=dueno["headers"],
        files={"archivo": ("logo.png", PNG)},
    )
    assert subida_real.status_code == 200, subida_real.text

    rollbacks.clear()
    with monkeypatch.context() as m:
        m.setattr(panel, "conectar_bd", ConexionDeadlockCommit)
        borrado = client.delete("/panel/imagen/logo", headers=dueno["headers"])
    assert borrado.status_code == 503
    assert borrado.headers.get("retry-after") == "2"
    assert rollbacks


def test_pillow_con_correccion_de_metadatos_png():
    """M04: tanto el pin como la biblioteca cargada deben incluir la corrección EXIF."""
    from importlib.metadata import version
    from pathlib import Path

    instalada = version("pillow")
    assert int(instalada.split(".")[0]) >= 13
    requisitos = (Path(__file__).parents[1] / "requirements.txt").read_text().lower().splitlines()
    assert f"pillow=={instalada}" in [linea.split(" ")[0] for linea in requisitos]


def test_a13_limite_antes_del_analisis_y_margen_multipart(client, dueno):
    origen = "http://localhost:5500"
    exceso = b"x" * (64 * 1024 + 1)
    r = client.post("/login", content=exceso, headers={"Content-Type": "application/json", "Origin": origen})
    assert r.status_code == 413
    assert r.headers["access-control-allow-origin"] == origen and r.headers["x-request-id"]
    assert client.post("/login", content=exceso[:-1]).status_code == 422
    for tipo in ("logo", "portada"):
        ruta = f"/panel/imagen/{tipo}"
        archivo = PNG.ljust(1024 * 1024, b"\0")
        assert client.put(ruta, headers=dueno["headers"], files={"archivo": ("a.png", archivo)}).status_code == 200
        assert client.put(ruta, headers=dueno["headers"], content=archivo + exceso).status_code == 413


def test_a13_rechazo_temprano_sin_analizar_ni_leer_el_resto(app):
    import asyncio
    from main import LimiteCuerpo, MAX_CUERPO

    async def analizar(*args):
        raise AssertionError("La petición excesiva llegó al analizador")

    async def comprobar(cabeceras, partes):
        mensajes = []
        async def recibir():
            return {"type": "http.request", "body": partes.pop(0), "more_body": True}

        async def enviar(mensaje):
            mensajes.append(mensaje)

        scope = {"type": "http", "method": "POST", "path": "/login", "headers": cabeceras}
        await LimiteCuerpo(analizar)(scope, recibir, enviar)
        assert mensajes[0]["status"] == 413 and not partes

    asyncio.run(comprobar([(b"content-length", str(MAX_CUERPO + 1).encode())], []))
    for cabeceras in ([], [(b"content-length", b"1")]):
        asyncio.run(comprobar(cabeceras, [b"x" * MAX_CUERPO, b"x"]))


def test_b08_logo_portada_e_iconos_sin_imagemath(client, negocio, dueno, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "PIL.ImageMath", None)
    base = f"/publico/{negocio['slug']}"
    for tipo in ("logo", "portada"):
        ruta = "/panel/imagen/" + tipo
        for formato in ("JPEG", "PNG", "WEBP", "TIFF"):
            datos = io.BytesIO()
            Image.new("RGB", (32, 24), "navy").save(datos, formato)
            r = client.put(ruta, files={"archivo": ("imagen", datos.getvalue())}, headers=dueno["headers"])
            if formato == "TIFF":
                assert r.status_code == 400
                continue
            assert r.status_code == 200
            with Image.open(io.BytesIO(client.get(r.json()["url"]).content)) as imagen:
                assert imagen.format == formato and imagen.size == (32, 24)
    for lado, opcion in ((192, ""), (512, ""), (512, "?maskable=true")):
        icono = client.get(f"{base}/icono/{lado}{opcion}")
        assert icono.status_code == 200
        with Image.open(io.BytesIO(icono.content)) as imagen:
            assert imagen.format == "PNG" and imagen.size == (lado, lado)


def test_a03_imagen_de_borrador_solo_con_su_url_de_vista_previa(client, dueno, negocio, sql):
    sql("UPDATE negocios SET publicado=0 WHERE id=%s", (negocio["id"],))
    for tipo in ("logo", "portada"):
        def subir():
            return client.put("/panel/imagen/" + tipo, headers=dueno["headers"],
                              files={"archivo": ("imagen.png", PNG)}).json()["url"]
        url = subir()
        assert client.get(url).headers["cache-control"] == "private, no-store"
        assert client.get(url.split("?")[0]).status_code == 404
        assert client.get(subir()).status_code == 200
        assert client.get(url).status_code == 404
    assert client.get("/publico/" + negocio["slug"]).status_code == 404


def test_iconos_de_negocio_llenan_el_cuadro_y_conservan_el_color(client, negocio, dueno):
    # Una franja central entre dos bandas detecta tanto márgenes como deformación.
    color = (11, 31, 51)
    for ancho, alto in ((120, 360), (360, 120), (120, 120)):
        foto = Image.new("RGB", (ancho, alto), "red")
        x, y = (ancho - 120) // 2, (alto - 120) // 2
        foto.paste(color, (x, y, x + 120, y + 120))
        foto.paste((0, 196, 220), (x + 40, y + 40, x + 80, y + 80))
        archivo = io.BytesIO()
        foto.save(archivo, "PNG")
        r = client.put("/panel/imagen/logo", headers=dueno["headers"],
                       files={"archivo": ("logo.png", archivo.getvalue())})
        assert r.status_code == 200
        for lado, sufijo in ((192, ""), (512, ""), (512, "?maskable=true")):
            respuesta = client.get(f"/publico/{negocio['slug']}/icono/{lado}{sufijo}")
            assert respuesta.status_code == 200
            with Image.open(io.BytesIO(respuesta.content)) as icono:
                assert icono.mode == "RGB" and icono.size == (lado, lado)
                for punto in ((0, 0), (0, lado - 1), (lado - 1, 0), (lado - 1, lado - 1)):
                    assert icono.getpixel(punto) == color
                assert icono.getpixel((lado // 2, lado // 2)) == (0, 196, 220)
