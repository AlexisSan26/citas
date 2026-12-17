-- Migración 005: cada cita guarda el precio con el que se agendó
USE citas;

ALTER TABLE citas ADD COLUMN precio DECIMAL(8,2) NULL AFTER servicio_id;

-- Las citas que ya existen toman el precio actual de su servicio.
SET SQL_SAFE_UPDATES = 0;
UPDATE citas c JOIN servicios s ON s.id = c.servicio_id SET c.precio = s.precio WHERE c.precio IS NULL;
SET SQL_SAFE_UPDATES = 1;