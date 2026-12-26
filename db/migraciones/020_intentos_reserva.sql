CREATE TABLE intentos_reserva (
  negocio_id INT UNSIGNED NOT NULL,
  intento BINARY(32) NOT NULL,
  solicitud BINARY(32) NOT NULL,
  token_huella BINARY(32) NOT NULL,
  cita_id BIGINT UNSIGNED NOT NULL,
  vence_utc DATETIME NOT NULL,
  PRIMARY KEY (negocio_id, intento),
  CONSTRAINT fk_intentos_cita FOREIGN KEY (negocio_id, cita_id)
    REFERENCES citas (negocio_id, id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
