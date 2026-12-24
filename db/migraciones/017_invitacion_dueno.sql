-- Antes de desplegar. Las cuentas existentes no requieren activación.
ALTER TABLE usuarios
  ADD COLUMN invitacion_hash BINARY(32) NULL,
  ADD COLUMN invitacion_vence_utc DATETIME NULL,
  ADD UNIQUE KEY uq_usuarios_invitacion (invitacion_hash);
