CREATE TABLE clics_portada (
    accion ENUM('probar','demo') NOT NULL PRIMARY KEY,
    total BIGINT UNSIGNED NOT NULL DEFAULT 0
) ENGINE=InnoDB;

CREATE TABLE primeras_reservas (
    negocio_id INT UNSIGNED NOT NULL PRIMARY KEY,
    fecha DATE NOT NULL,
    CONSTRAINT fk_primera_reserva FOREIGN KEY (negocio_id) REFERENCES negocios(id)
) ENGINE=InnoDB;
