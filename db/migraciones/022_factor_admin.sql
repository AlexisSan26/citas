CREATE TABLE factor_admin (
  usuario_id INT UNSIGNED PRIMARY KEY,
  secreto VARBINARY(255) NOT NULL,
  ultimo_paso BIGINT UNSIGNED NOT NULL,
  respaldos JSON NOT NULL,
  CONSTRAINT fk_factor_admin FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
