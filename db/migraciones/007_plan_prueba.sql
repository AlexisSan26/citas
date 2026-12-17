-- Migración 007: distinguir negocios en prueba
USE citas;
ALTER TABLE negocios ADD COLUMN plan ENUM('prueba','pagado') NOT NULL DEFAULT 'pagado';