-- Migración 012: reforzar límites del catálogo y capacidad del precio histórico.
-- Requiere migraciones 001-011 aplicadas. Ejecutar manualmente después de validar.
--
-- PREVALIDACIÓN OBLIGATORIA: cada consulta debe devolver cero filas.
-- Si hay resultados, corregirlos manualmente antes de continuar; no se alteran
-- precios ni duraciones históricos de forma automática.
--
-- 1) Servicios principales y variantes: mismo rango que ServicioDatos/ServicioVarianteDatos.
-- SELECT id, negocio_id, precio, duracion_min FROM servicios
-- WHERE precio < 0 OR precio > 99999
--    OR duracion_min < 5 OR duracion_min > 480 OR MOD(duracion_min, 5) <> 0;
--
-- 2) Extras: mismo rango que ServicioExtraDatos.
-- SELECT id, negocio_id, precio, duracion_min FROM servicio_extras
-- WHERE precio < 0 OR precio > 99999
--    OR duracion_min > 480 OR MOD(duracion_min, 5) <> 0;
--
-- 3) Precio histórico de citas: la migración 005 debió rellenar los registros existentes.
-- SELECT id, negocio_id, precio FROM citas
-- WHERE precio IS NULL OR precio < 0;
--
-- 4) Snapshots de extras históricos.
-- SELECT id, negocio_id, cita_id, precio, duracion_min FROM cita_extras
-- WHERE precio < 0 OR precio > 99999
--    OR duracion_min > 480 OR MOD(duracion_min, 5) <> 0;
--
-- DECIMAL(10,2) admite hasta 99,999,999.99. El máximo teórico del paquete
-- permitido por la API (servicio + 20 extras de hasta 99,999) es 2,099,979.00.
-- DECIMAL(8,2) no podía almacenar ese total y podía provocar un error 500
-- al confirmar una combinación válida de extras.
--
-- MySQL 8.0.16+ aplica CHECK constraints.

USE citas;

ALTER TABLE servicios
  ADD CONSTRAINT ck_servicios_precio CHECK (precio BETWEEN 0 AND 99999),
  ADD CONSTRAINT ck_servicios_duracion
    CHECK (duracion_min BETWEEN 5 AND 480 AND MOD(duracion_min, 5) = 0);

ALTER TABLE servicio_extras
  ADD CONSTRAINT ck_servicio_extras_precio_max CHECK (precio <= 99999),
  ADD CONSTRAINT ck_servicio_extras_duracion_paso CHECK (MOD(duracion_min, 5) = 0);

ALTER TABLE cita_extras
  ADD CONSTRAINT ck_cita_extras_precio_max CHECK (precio <= 99999),
  ADD CONSTRAINT ck_cita_extras_duracion_paso CHECK (MOD(duracion_min, 5) = 0);

ALTER TABLE citas
  MODIFY COLUMN precio DECIMAL(10,2) NOT NULL,
  ADD CONSTRAINT ck_citas_precio CHECK (precio >= 0);
