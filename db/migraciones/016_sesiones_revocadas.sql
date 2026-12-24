-- Antes de desplegar. No se guardan credenciales.
CREATE TABLE sesiones_revocadas (
  usuario_id INT UNSIGNED NOT NULL,
  sesion VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  expira BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (usuario_id, sesion),
  KEY idx_revocadas_expira (expira),
  CONSTRAINT fk_revocadas_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB;
