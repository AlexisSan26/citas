CREATE TABLE movimientos_cita (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  negocio_id INT UNSIGNED NOT NULL,
  cita_id BIGINT UNSIGNED NOT NULL,
  fecha_anterior DATE NOT NULL,
  hora_anterior TIME NOT NULL,
  fecha_nueva DATE NOT NULL,
  hora_nueva TIME NOT NULL,
  origen ENUM('panel','cliente') NOT NULL,
  creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_movimientos_cita (negocio_id, cita_id, id),
  CONSTRAINT fk_movimientos_cita FOREIGN KEY (negocio_id, cita_id)
    REFERENCES citas (negocio_id, id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
