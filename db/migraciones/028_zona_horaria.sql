-- Conservar fechas y horas locales. Las suscripciones siguen el calendario del centro.
ALTER TABLE negocios
    ADD COLUMN zona_horaria VARCHAR(64) NOT NULL DEFAULT 'America/Mexico_City';
