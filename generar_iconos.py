"""
Genera los iconos de Agenda Ya (calendario blanco con palomita) en web/icons/.
Se corre una sola vez desde la raíz del repo:
    pip install pillow
    python generar_iconos.py
Solo usa formas (sin fuentes), así funciona igual en Windows, Mac y Linux.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

AZUL = "#2563EB"
VERDE = "#14B8A6"
BLANCO = "#FFFFFF"
RADIO_ESQUINAS = 0.22


def fondo_degradado(tam):
    niveles = Image.new("L", (tam, tam))
    paso = 255 / (2 * (tam - 1))
    niveles.putdata([round((x + y) * paso) for y in range(tam) for x in range(tam)])
    return ImageOps.colorize(niveles, black=AZUL, white=VERDE)


def dibujar(tam, escala, archivo, redondeo=0):
    # Las máscaras se reducen para suavizar el dibujo y, si corresponde, las esquinas.
    lado = tam * 4
    mascara = Image.new("L", (lado, lado))
    dibujo = ImageDraw.Draw(mascara)
    grosor = round(0.059 * lado * escala)

    def punto(x, y):
        return tuple(round((0.5 + (valor - 0.5) * escala) * (lado - 1)) for valor in (x, y))

    def trazo(*coordenadas):
        puntos = [punto(x, y) for x, y in coordenadas]
        dibujo.line(puntos, fill=255, width=grosor, joint="curve")
        radio = (grosor - 1) / 2
        for x, y in (puntos[0], puntos[-1]):
            dibujo.ellipse((x - radio, y - radio, x + radio, y + radio), fill=255)

    dibujo.rounded_rectangle(
        (punto(0.19, 0.235), punto(0.81, 0.80)),
        radius=round(0.10 * lado * escala), outline=255, width=grosor,
    )
    trazo((0.34, 0.18), (0.34, 0.30))
    trazo((0.66, 0.18), (0.66, 0.30))
    trazo((0.225, 0.41), (0.775, 0.41))
    trazo((0.365, 0.595), (0.455, 0.685), (0.64, 0.505))

    icono = fondo_degradado(tam)
    icono.paste(BLANCO, (0, 0), mascara.resize((tam, tam), Image.Resampling.LANCZOS))
    if redondeo:
        esquinas = Image.new("L", (lado, lado))
        ImageDraw.Draw(esquinas).rounded_rectangle(
            (0, 0, lado - 1, lado - 1), radius=int(lado * redondeo), fill=255,
        )
        icono.putalpha(esquinas.resize((tam, tam), Image.Resampling.LANCZOS))
    icono.save(archivo, optimize=True)


if __name__ == "__main__":
    carpeta = Path(__file__).resolve().parent / "web" / "icons"
    carpeta.mkdir(parents=True, exist_ok=True)
    dibujar(192, 1.0, carpeta / "icon-192-v2.png", redondeo=RADIO_ESQUINAS)
    dibujar(512, 1.0, carpeta / "icon-512-v2.png", redondeo=RADIO_ESQUINAS)
    dibujar(192, 1.0, carpeta / "icon-192-apple-v2.png")
    # Reducir el calendario mantiene el dibujo dentro del círculo seguro de la máscara.
    dibujar(512, 0.86, carpeta / "icon-512-maskable-v2.png")
    print("Iconos creados en web/icons/")
