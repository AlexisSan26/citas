-- Conservar la publicación de los negocios anteriores sin atribuirles una fecha desconocida.
ALTER TABLE negocios
    ADD COLUMN publicado TINYINT(1) NOT NULL DEFAULT 1,
    ADD COLUMN publicado_el DATE NULL;
