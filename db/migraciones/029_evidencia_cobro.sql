-- Los recibos previos conservan NULL. No se atribuyen aceptaciones retroactivas.
ALTER TABLE cobros
    ADD COLUMN metodo ENUM('transferencia','mercado_pago') NULL,
    ADD COLUMN oferta_version VARCHAR(32) NULL,
    ADD COLUMN folio_aceptacion VARCHAR(64) NULL,
    ADD COLUMN verificado_utc DATETIME NULL;
