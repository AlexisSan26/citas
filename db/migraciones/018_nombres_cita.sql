-- Antes del despliegue. No se reconstruyen nombres de reservas anteriores.
ALTER TABLE citas
    ADD COLUMN servicio_nombre VARCHAR(80) NULL,
    ADD COLUMN prestador_nombre VARCHAR(80) NULL;
