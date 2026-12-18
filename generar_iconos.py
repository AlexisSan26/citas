"""
Genera los iconos de la app (unas tijeras blancas sobre fondo oscuro) en web/icons/.
Se corre una sola vez desde la raíz del repo:
    pip install pillow
    python generar_iconos.py
Solo usa formas (sin fuentes), así funciona igual en Windows, Mac y Linux.
"""
from pathlib import Path
from PIL import Image, ImageDraw

FONDO = "#2563eb"
BLANCO = "#ffffff"


def dibujar(tam, escala, redondeo, archivo):
    S = 4                                   # se dibuja 4 veces más grande y se reduce: bordes suaves
    n = tam * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=int(n * redondeo), fill=FONDO)

    def p(x, y):                            # coordenadas de un lienzo de 100x100, ajustadas a la escala
        return (n / 2 + (x - 50) * n / 100 * escala, n / 2 + (y - 50) * n / 100 * escala)

    grosor = int(n * 0.055 * escala)
    for sentido in (1, -1):                 # una hoja hacia arriba y otra hacia abajo
        anillo = p(24, 50 + 24 * sentido)
        radio = n * 0.105 * escala
        d.ellipse([anillo[0] - radio, anillo[1] - radio, anillo[0] + radio, anillo[1] + radio],
                  outline=BLANCO, width=grosor)
        d.line([p(30, 50 + 17 * sentido), p(80, 50 - 17 * sentido)], fill=BLANCO, width=grosor)
    punto = p(55, 50)
    r = n * 0.022 * escala
    d.ellipse([punto[0] - r, punto[1] - r, punto[0] + r, punto[1] + r], fill=FONDO)
    img.resize((tam, tam), Image.LANCZOS).save(archivo)


carpeta = Path("web/icons")
carpeta.mkdir(parents=True, exist_ok=True)
dibujar(192, 1.0, 0.22, carpeta / "icon-192.png")
dibujar(512, 1.0, 0.22, carpeta / "icon-512.png")
dibujar(512, 0.78, 0.0, carpeta / "icon-512-maskable.png")   # a sangre completa; las tijeras quedan en la zona segura
print("Iconos creados en web/icons/")