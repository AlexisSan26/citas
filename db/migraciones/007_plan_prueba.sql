-- Migración 007: distinguir negocios en prueba
ALTER TABLE negocios ADD COLUMN plan ENUM('prueba','pagado') NOT NULL DEFAULT 'pagado';