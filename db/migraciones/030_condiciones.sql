-- Sin registrar lecturas ni aceptaciones retrospectivas.
CREATE TABLE condiciones_usuario (
    usuario_id INT UNSIGNED NOT NULL,
    version VARCHAR(32) NOT NULL,
    accion ENUM('lectura','aceptacion') NOT NULL,
    origen ENUM('registro','invitacion','panel') NOT NULL,
    fecha_utc DATETIME NOT NULL,
    PRIMARY KEY (usuario_id, version),
    CONSTRAINT fk_condiciones_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB;
