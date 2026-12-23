-- Requiere MySQL 8/InnoDB y las migraciones 001 a 013.
-- Ejecutar primero solo la consulta de prevalidación. Debe devolver cero filas.
-- Ver docs/base-de-datos.md antes de ejecutar DDL.
SELECT s.id AS suscripcion_id, s.negocio_id, s.usuario_id
FROM push_suscripciones AS s
LEFT JOIN usuarios AS u ON u.id = s.usuario_id AND u.negocio_id = s.negocio_id
WHERE u.id IS NULL
ORDER BY s.id;

ALTER TABLE usuarios
  ADD UNIQUE KEY uq_usuarios_negocio_id (negocio_id, id);

ALTER TABLE push_suscripciones
  ADD KEY idx_push_negocio_usuario (negocio_id, usuario_id),
  ADD CONSTRAINT fk_push_negocio_usuario
    FOREIGN KEY (negocio_id, usuario_id)
    REFERENCES usuarios (negocio_id, id)
    ON DELETE CASCADE;
