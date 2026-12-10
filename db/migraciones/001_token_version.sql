-- Migración 001: versión de sesión por usuario
-- Al cambiar la contraseña se incrementa token_version y los tokens viejos dejan de servir.
USE citas;

ALTER TABLE usuarios
  ADD COLUMN token_version INT NOT NULL DEFAULT 0 AFTER rol;