ALTER TABLE cobros
    ADD COLUMN aplica_el DATE NOT NULL,
    ADD KEY idx_cobro_vigencia (negocio_id, aplica_el, id);

CREATE TABLE fundadores (
    lugar TINYINT UNSIGNED NOT NULL PRIMARY KEY,
    negocio_id INT UNSIGNED NOT NULL UNIQUE,
    desde DATE NOT NULL,
    perdido TINYINT(1) NOT NULL DEFAULT 0,
    CONSTRAINT fk_fundador_negocio FOREIGN KEY (negocio_id) REFERENCES negocios(id),
    CONSTRAINT ck_lugar_fundador CHECK (lugar BETWEEN 1 AND 10)
) ENGINE=InnoDB;
