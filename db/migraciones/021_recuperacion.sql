CREATE TABLE recuperacion_dueno (
  usuario_id INT UNSIGNED PRIMARY KEY,
  huella BINARY(32) NOT NULL UNIQUE,
  version_sesion INT UNSIGNED NOT NULL,
  vence_utc DATETIME NOT NULL,
  CONSTRAINT fk_recuperacion_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
