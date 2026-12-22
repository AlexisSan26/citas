-- Migración 010: unicidad global del WhatsApp de cada negocio.
-- Requiere migraciones 001-009 aplicadas. Ejecutar manualmente en una ventana de mantenimiento.
-- Los valores se normalizan a formato internacional 52 + 10 dígitos desde el backend.
--
-- PREVALIDACIÓN OBLIGATORIA: debe devolver cero filas antes del ALTER.
-- Si aparecen duplicados, revisar con el usuario qué negocio conserva el número.
-- No borrar ni modificar números automáticamente.
--
-- 1) Duplicados exactos: debe devolver cero filas.
-- SELECT whatsapp, COUNT(*) AS cantidad, GROUP_CONCAT(id ORDER BY id) AS negocios
-- FROM negocios
-- WHERE whatsapp IS NOT NULL
-- GROUP BY whatsapp
-- HAVING COUNT(*) > 1;
--
-- 2) Valores no normalizados: debe devolver cero filas. Si hay resultados,
-- revisar y normalizar manualmente a 52 + 10 dígitos antes de continuar.
-- SELECT id, whatsapp
-- FROM negocios
-- WHERE whatsapp IS NOT NULL
--   AND whatsapp NOT REGEXP '^52[0-9]{10}

USE citas;

ALTER TABLE negocios
  ADD UNIQUE KEY uq_negocios_whatsapp (whatsapp);
;
--
-- MySQL permite múltiples NULL en un índice UNIQUE, por lo que los negocios sin
-- WhatsApp configurado no se ven afectados. No se modifica ningún número automáticamente.

USE citas;

ALTER TABLE negocios
  ADD UNIQUE KEY uq_negocios_whatsapp (whatsapp);
