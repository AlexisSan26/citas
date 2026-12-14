"""
Genera las llaves VAPID para los avisos push. Se corre UNA sola vez:
    python generar_vapid.py
Copia las tres líneas que imprime a tu .env y a las variables de entorno de Render.
Si cambias las llaves después, los celulares ya suscritos dejan de recibir avisos
y el dueño tiene que desactivar y volver a activar los avisos.
"""
import base64
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).decode().rstrip("=")


v = Vapid()
v.generate_keys()
privada = _b64(v.private_key.private_numbers().private_value.to_bytes(32, "big"))
publica = _b64(v.public_key.public_bytes(serialization.Encoding.X962,
                                         serialization.PublicFormat.UncompressedPoint))
print(f"VAPID_PUBLIC_KEY={publica}")
print(f"VAPID_PRIVATE_KEY={privada}")
print("VAPID_SUBJECT=mailto:sanchezportilla300@gmail.com")