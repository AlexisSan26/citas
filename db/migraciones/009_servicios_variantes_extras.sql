-- Migración 009: servicios con variantes, extras y desglose histórico por cita.
-- Requiere migraciones 001-008 aplicadas. No elimina ni reescribe servicios existentes.
USE citas;

-- Una fila de servicios puede ser un servicio principal (padre_id NULL) o una variante
-- (padre_id apunta al servicio principal). Los servicios actuales siguen siendo válidos.
ALTER TABLE servicios
  ADD COLUMN padre_id INT UNSIGNED NULL AFTER negocio_id,
  ADD KEY idx_servicios_padre (negocio_id, padre_id),
  ADD CONSTRAINT fk_servicios_padre
    FOREIGN KEY (negocio_id, padre_id)
    REFERENCES servicios (negocio_id, id)
    ON DELETE RESTRICT;

-- Opciones adicionales que el cliente puede sumar a un servicio principal.
CREATE TABLE servicio_extras (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id INT UNSIGNED NOT NULL,
  servicio_id INT UNSIGNED NOT NULL,
  nombre VARCHAR(80) NOT NULL,
  precio DECIMAL(8,2) NOT NULL DEFAULT 0,
  duracion_min SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  activo TINYINT(1) NOT NULL DEFAULT 1,
  orden SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_servicio_extras_negocio_id (negocio_id, id),
  KEY idx_servicio_extras_servicio (negocio_id, servicio_id, activo, orden),
  CONSTRAINT fk_servicio_extras_negocio
    FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE,
  CONSTRAINT fk_servicio_extras_servicio
    FOREIGN KEY (negocio_id, servicio_id)
    REFERENCES servicios (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT ck_servicio_extras_precio CHECK (precio >= 0),
  CONSTRAINT ck_servicio_extras_duracion CHECK (duracion_min BETWEEN 0 AND 480)
) ENGINE=InnoDB;

-- Cada cita conserva el nombre, precio y tiempo exactos de los extras contratados.
-- No depende de que el negocio mantenga activos o sin cambios sus extras en el futuro.
ALTER TABLE citas
  ADD UNIQUE KEY uq_citas_negocio_id (negocio_id, id);

CREATE TABLE cita_extras (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id INT UNSIGNED NOT NULL,
  cita_id BIGINT UNSIGNED NOT NULL,
  extra_id INT UNSIGNED NULL,
  nombre VARCHAR(80) NOT NULL,
  precio DECIMAL(8,2) NOT NULL,
  duracion_min SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  KEY idx_cita_extras_cita (negocio_id, cita_id),
  CONSTRAINT fk_cita_extras_cita
    FOREIGN KEY (negocio_id, cita_id)
    REFERENCES citas (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_cita_extras_extra
    FOREIGN KEY (negocio_id, extra_id)
    REFERENCES servicio_extras (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT ck_cita_extras_precio CHECK (precio >= 0),
  CONSTRAINT ck_cita_extras_duracion CHECK (duracion_min BETWEEN 0 AND 480)
) ENGINE=InnoDB;
