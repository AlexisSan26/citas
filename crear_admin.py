"""
Crea tu usuario de superadmin (o le cambia la contraseña si ya existe).
Usa la base de datos de tu .env.  Ejecutar en la Terminal de PyCharm:  python crear_admin.py
"""
from getpass import getpass

from passlib.context import CryptContext
from models import validar_password_bcrypt
from database import conectar_bd, cerrar_recursos

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def main():
    email = input("Correo del superadmin: ").strip().lower()
    if "@" not in email:
        raise SystemExit("Correo no válido.")
    password = getpass("Contraseña (mínimo 10 caracteres, no se ve al escribir): ")
    if not 10 <= len(password) <= 72:
        raise SystemExit("La contraseña debe tener entre 10 y 72 caracteres.")
    try:
        validar_password_bcrypt(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if getpass("Repite la contraseña: ") != password:
        raise SystemExit("Las contraseñas no coinciden.")

    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT id, rol FROM usuarios WHERE email = %s", (email,))
        usuario = cursor.fetchone()
        if usuario and usuario["rol"] != "admin":
            raise SystemExit("Ese correo ya es de un dueño. Usa otro para el superadmin.")
        if usuario:
            cursor.execute("UPDATE usuarios SET password_hash = %s, activo = 1, "
                           "token_version = token_version + 1 WHERE id = %s",
                           (pwd_context.hash(password), usuario["id"]))
        else:
            cursor.execute("INSERT INTO usuarios (negocio_id, email, password_hash, rol) "
                           "VALUES (NULL, %s, %s, 'admin')", (email, pwd_context.hash(password)))
        conexion.commit()
        print("Listo. Ya puedes entrar en /admin con ese correo.")
    finally:
        cerrar_recursos(cursor, conexion)


if __name__ == "__main__":
    main()