CREATE TABLE limites_acceso (
  clave BINARY(32) PRIMARY KEY,
  cantidad INT UNSIGNED NOT NULL,
  vence BIGINT UNSIGNED NOT NULL,
  esperar_hasta BIGINT UNSIGNED NOT NULL DEFAULT 0,
  KEY idx_limites_vence (vence)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
