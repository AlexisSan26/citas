-- Migración 010: unicidad global del WhatsApp de cada negocio.
-- Requiere migraciones 001-009 aplicadas. Ejecutar manualmente en una ventana de mantenimiento.
-- Los valores se normalizan a formato internacional 52 + 10 dígitos desde el backend.
--
-- PREVALIDACIÓN OBLIGATORIA: ambas consultas deben devolver cero filas antes del ALTER.
-- Si aparecen duplicados o valores no normalizados, revisar y corregir manualmente.
-- No borrar ni modificar números automáticamente.
--
-- 1) Duplicados exactos:
-- SELECT whatsapp, COUNT(*) AS cantidad, GROUP_CONCAT(id ORDER BY id) AS negocios
-- FROM negocios
-- WHERE whatsapp IS NOT NULL
-- GROUP BY whatsapp
-- HAVING COUNT(*) > 1;
--
-- 2) Valores no normalizados: deben ser NULL o 52 seguido de diez dígitos.
-- SELECT id, whatsapp
-- FROM negocios
-- WHERE whatsapp IS NOT NULL
--   AND whatsapp NOT REGEXP '^52[0-9]{10}$';
--
-- MySQL permite múltiples NULL en un índice UNIQUE.

USE citas;

ALTER TABLE negocios
  ADD UNIQUE KEY uq_negocios_whatsapp (whatsapp);
