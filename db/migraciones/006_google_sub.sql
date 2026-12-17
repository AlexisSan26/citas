-- Migración 006: entrar con Google (identificador fijo de la cuenta de Google de cada usuario)
USE citas;

ALTER TABLE usuarios
  ADD COLUMN google_sub VARCHAR(255) NULL AFTER password_hash,
  ADD UNIQUE KEY uq_usuarios_google (google_sub);