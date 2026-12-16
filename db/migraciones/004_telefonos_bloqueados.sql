-- Migración 004: números bloqueados por negocio (los maneja el dueño desde su panel)
USE citas;

CREATE TABLE telefonos_bloqueados (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id  INT UNSIGNED NOT NULL,
  telefono    CHAR(10) NOT NULL,              -- 10 dígitos, sin lada 52
  motivo      VARCHAR(120) NULL,
  creado_en   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_bloqueado_negocio_tel (negocio_id, telefono),
  CONSTRAINT fk_bloqueado_negocio FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;
