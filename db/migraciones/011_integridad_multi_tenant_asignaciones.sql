-- Migración 011: integridad multi-tenant de asignaciones prestador-servicio.
-- Requiere migraciones 001-010 aplicadas. Ejecutar manualmente después de validar.
--
-- PREVALIDACIÓN OBLIGATORIA: debe devolver cero filas.
-- Detecta asignaciones cuyo prestador y servicio pertenecen a negocios distintos.
-- SELECT ps.prestador_id, ps.servicio_id,
--        p.negocio_id AS negocio_prestador, s.negocio_id AS negocio_servicio
-- FROM prestador_servicios ps
-- JOIN prestadores p ON p.id = ps.prestador_id
-- JOIN servicios s ON s.id = ps.servicio_id
-- WHERE p.negocio_id <> s.negocio_id;
--
-- Si devuelve filas, corregir cada asignación manualmente con el propietario.
-- No eliminar ni reasignar relaciones automáticamente.
--
-- Se copia el tenant desde el prestador después de la prevalidación y se agrega
-- una FK compuesta hacia ambos padres. Así MySQL impide relaciones cruzadas incluso
-- si una futura ruta o proceso escribe directamente en la tabla.
USE citas;

ALTER TABLE prestador_servicios
  ADD COLUMN negocio_id INT UNSIGNED NULL AFTER prestador_id;

UPDATE prestador_servicios ps
JOIN prestadores p ON p.id = ps.prestador_id
SET ps.negocio_id = p.negocio_id;

ALTER TABLE prestador_servicios
  MODIFY COLUMN negocio_id INT UNSIGNED NOT NULL,
  ADD KEY idx_ps_negocio_servicio (negocio_id, servicio_id),
  ADD CONSTRAINT fk_ps_negocio_prestador
    FOREIGN KEY (negocio_id, prestador_id)
    REFERENCES prestadores (negocio_id, id)
    ON DELETE CASCADE,
  ADD CONSTRAINT fk_ps_negocio_servicio
    FOREIGN KEY (negocio_id, servicio_id)
    REFERENCES servicios (negocio_id, id)
    ON DELETE CASCADE;
