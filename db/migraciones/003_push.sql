-- Migración 003: avisos push al celular del dueño (una fila por dispositivo suscrito)
USE citas;

CREATE TABLE push_suscripciones (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id  INT UNSIGNED NOT NULL,
  usuario_id  INT UNSIGNED NOT NULL,
  endpoint    VARCHAR(500) NOT NULL,          -- dirección que da el navegador para avisarle a ese dispositivo
  p256dh      VARCHAR(255) NOT NULL,          -- llaves para cifrar el aviso
  auth        VARCHAR(100) NOT NULL,
  creada_en   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_push_endpoint (endpoint),
  KEY idx_push_negocio (negocio_id),
  CONSTRAINT fk_push_negocio FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE,
  CONSTRAINT fk_push_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
) ENGINE=InnoDB;