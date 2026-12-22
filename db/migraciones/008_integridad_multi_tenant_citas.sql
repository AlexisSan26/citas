-- Migración 008: integridad multi-tenant de las referencias de citas.
-- Compatible con MySQL 8 / InnoDB.
--
-- PREVALIDACIÓN (debe devolver 0 en ambas consultas antes de ejecutar los ALTER):
-- SELECT COUNT(*) AS prestadores_cruzados
-- FROM citas c JOIN prestadores p ON p.id = c.prestador_id
-- WHERE c.negocio_id <> p.negocio_id;
--
-- SELECT COUNT(*) AS servicios_cruzados
-- FROM citas c JOIN servicios s ON s.id = c.servicio_id
-- WHERE c.negocio_id <> s.negocio_id;
--
-- Si alguna consulta devuelve filas, corregir esos datos manualmente antes de
-- continuar. No se eliminan ni modifican citas automáticamente.
--
-- Las claves foráneas compuestas complementan las FK actuales: garantizan en
-- MySQL que el negocio de la cita coincida con el negocio del prestador y servicio.

USE citas;

ALTER TABLE prestadores
  ADD UNIQUE KEY uq_prestadores_negocio_id (negocio_id, id);

ALTER TABLE servicios
  ADD UNIQUE KEY uq_servicios_negocio_id (negocio_id, id);

ALTER TABLE citas
  ADD CONSTRAINT fk_citas_negocio_prestador
    FOREIGN KEY (negocio_id, prestador_id)
    REFERENCES prestadores (negocio_id, id),
  ADD CONSTRAINT fk_citas_negocio_servicio
    FOREIGN KEY (negocio_id, servicio_id)
    REFERENCES servicios (negocio_id, id);
