-- Migración 002: logo y portada de cada negocio, guardados en la base
USE citas;

CREATE TABLE imagenes (
  negocio_id     INT UNSIGNED NOT NULL,
  tipo           ENUM('logo','portada') NOT NULL,
  mime           VARCHAR(30) NOT NULL,
  datos          MEDIUMBLOB NOT NULL,
  actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (negocio_id, tipo),
  CONSTRAINT fk_imagenes_negocio FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;