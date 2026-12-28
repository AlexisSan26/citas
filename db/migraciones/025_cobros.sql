-- Aplicar una sola vez con escrituras suspendidas. No había cobros acreditados.
ALTER TABLE negocios
    MODIFY plan ENUM('prueba','pagado','cortesia','invitacion') NOT NULL DEFAULT 'prueba';

CREATE TABLE cobros (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    negocio_id INT UNSIGNED NOT NULL,
    referencia VARCHAR(100) NOT NULL,
    importe DECIMAL(12,2) NOT NULL,
    nivel ENUM('solo','equipo','barberia') NOT NULL,
    meses SMALLINT UNSIGNED NOT NULL,
    desde DATE NOT NULL,
    hasta DATE NOT NULL,
    fecha_pago DATE NOT NULL,
    operador_id INT UNSIGNED NOT NULL,
    UNIQUE KEY uq_cobro_referencia (referencia),
    KEY idx_cobro_negocio (negocio_id, id),
    CONSTRAINT fk_cobro_negocio FOREIGN KEY (negocio_id) REFERENCES negocios(id),
    CONSTRAINT fk_cobro_operador FOREIGN KEY (operador_id) REFERENCES usuarios(id),
    CONSTRAINT ck_cobro_periodo CHECK (meses > 0 AND importe > 0 AND hasta >= desde)
) ENGINE=InnoDB;

UPDATE negocios SET plan='cortesia', vence_el='2027-01-31' WHERE plan='pagado';
