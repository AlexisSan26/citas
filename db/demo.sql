-- =====================================================
-- Solo en una base local desechable y vacía de datos, después de 018.
-- =====================================================
INSERT INTO negocios (nombre, slug, tipo, whatsapp, mensaje_bienvenida)
VALUES ('Barbería El Filo', 'elfilo', 'barberia', '522281234567', 'Agenda tu cita en 1 minuto');

SET @n = LAST_INSERT_ID();

INSERT INTO prestadores (negocio_id, nombre) VALUES (@n, 'Luis'), (@n, 'Mario');
SET @luis = (SELECT id FROM prestadores WHERE nombre='Luis' AND negocio_id=@n);
SET @mario = (SELECT id FROM prestadores WHERE nombre='Mario' AND negocio_id=@n);

INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES
  (@n, 'Corte', 150, 30), (@n, 'Barba', 100, 30), (@n, 'Corte + barba', 220, 60);
SET @corte = (SELECT id FROM servicios WHERE nombre='Corte' AND negocio_id=@n);
SET @barba = (SELECT id FROM servicios WHERE nombre='Barba' AND negocio_id=@n);
SET @combo = (SELECT id FROM servicios WHERE nombre='Corte + barba' AND negocio_id=@n);

INSERT INTO prestador_servicios (prestador_id, servicio_id, negocio_id) VALUES
  (@luis,@corte,@n),(@luis,@barba,@n),(@luis,@combo,@n),(@mario,@corte,@n);

-- Lunes a viernes (0-4) y domingo (6) de 3 pm a 11 pm; sábado descansa
INSERT INTO horarios (prestador_id, dia_semana, hora_inicio, hora_fin)
SELECT p.id, d.dia, '15:00:00', '23:00:00'
FROM (SELECT @luis AS id UNION SELECT @mario) p
CROSS JOIN (SELECT 0 AS dia UNION SELECT 1 UNION SELECT 2 UNION SELECT 3
            UNION SELECT 4 UNION SELECT 6) d;

INSERT INTO citas (negocio_id, prestador_id, servicio_id, precio, cliente_nombre,
                   cliente_telefono, fecha, hora_inicio, hora_fin, token)
VALUES (@n, @luis, @corte, 150, 'Cliente Prueba', '2281112233',
        DATE_ADD(CURDATE(), INTERVAL 1 DAY), '17:00:00', '17:30:00',
        REPLACE(UUID(), '-', ''));

-- =====================================================
-- PRUEBAS RÁPIDAS (ejecútalas una por una)
-- =====================================================
-- 1) Debe FALLAR (cita doble, mismo prestador, fecha y hora):
-- INSERT INTO citas (negocio_id, prestador_id, servicio_id, precio, cliente_nombre,
--   cliente_telefono, fecha, hora_inicio, hora_fin, token)
-- VALUES (@n, @luis, @corte, 150, 'Otro', '2289998877',
--   DATE_ADD(CURDATE(), INTERVAL 1 DAY), '17:00:00', '17:30:00', REPLACE(UUID(),'-',''));

-- 2) Cancelar y volver a reservar esa hora SÍ debe funcionar:
-- UPDATE citas SET estado='cancelada' WHERE cliente_nombre='Cliente Prueba';
-- (repite el INSERT de arriba y ahora debe pasar)

-- 3) Ver todo:
-- SHOW TABLES;
-- SELECT * FROM citas;
