-- Antes de desplegar. Las cuentas anteriores quedan sin evidencia retroactiva.
ALTER TABLE usuarios
    ADD COLUMN aviso_version VARCHAR(32) NULL,
    ADD COLUMN aviso_aceptado_utc DATETIME NULL;
