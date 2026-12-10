-- =====================================================
-- Fase 1: base de datos del sistema de citas (MySQL 8)
-- Ejecutar en MySQL Workbench: abrir el archivo y dar clic al rayo
-- =====================================================

CREATE DATABASE IF NOT EXISTS citas
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE citas;

-- 1. NEGOCIOS: cada barbería o salón (incluye la personalización)
CREATE TABLE negocios (
  id                 INT UNSIGNED NOT NULL AUTO_INCREMENT,
  nombre             VARCHAR(120) NOT NULL,
  slug               VARCHAR(60)  NOT NULL,           -- URL: /elfilo
  tipo               ENUM('barberia','unas','otro') NOT NULL DEFAULT 'barberia',
  whatsapp           VARCHAR(15)  NULL,               -- 522281234567
  plantilla          VARCHAR(30)  NOT NULL DEFAULT 'clasica',
  tema               ENUM('claro','oscuro') NOT NULL DEFAULT 'claro',
  color_principal    CHAR(7)      NOT NULL DEFAULT '#b8891a',
  color_fondo        CHAR(7)      NOT NULL DEFAULT '#ffffff',
  logo_url           VARCHAR(255) NULL,
  portada_url        VARCHAR(255) NULL,
  mensaje_bienvenida VARCHAR(255) NULL,
  instagram          VARCHAR(60)  NULL,
  direccion          VARCHAR(200) NULL,
  activo             TINYINT(1)   NOT NULL DEFAULT 1,
  vence_el           DATE         NULL,               -- para cobro manual
  creado_en          TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_negocios_slug (slug)
) ENGINE=InnoDB;

-- 2. USUARIOS: quién entra al panel (negocio_id NULL = administrador tuyo)
CREATE TABLE usuarios (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id    INT UNSIGNED NULL,
  email         VARCHAR(150) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,                -- nunca la contraseña en texto
  rol           ENUM('admin','dueno','prestador') NOT NULL DEFAULT 'dueno',
  activo        TINYINT(1)   NOT NULL DEFAULT 1,
  creado_en     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_usuarios_email (email),
  CONSTRAINT fk_usuarios_negocio FOREIGN KEY (negocio_id)
    REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 3. PRESTADORES: barberos, manicuristas, estilistas
CREATE TABLE prestadores (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id INT UNSIGNED NOT NULL,
  nombre     VARCHAR(80)  NOT NULL,
  activo     TINYINT(1)   NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  KEY idx_prestadores_negocio (negocio_id),
  CONSTRAINT fk_prestadores_negocio FOREIGN KEY (negocio_id)
    REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 4. SERVICIOS: lo que se ofrece
CREATE TABLE servicios (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id   INT UNSIGNED NOT NULL,
  nombre       VARCHAR(80)  NOT NULL,
  precio       DECIMAL(8,2) NOT NULL DEFAULT 0,
  duracion_min SMALLINT UNSIGNED NOT NULL DEFAULT 30,
  activo       TINYINT(1)   NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  KEY idx_servicios_negocio (negocio_id),
  CONSTRAINT fk_servicios_negocio FOREIGN KEY (negocio_id)
    REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 5. PRESTADOR_SERVICIOS: qué servicio hace cada prestador
CREATE TABLE prestador_servicios (
  prestador_id INT UNSIGNED NOT NULL,
  servicio_id  INT UNSIGNED NOT NULL,
  PRIMARY KEY (prestador_id, servicio_id),
  CONSTRAINT fk_ps_prestador FOREIGN KEY (prestador_id)
    REFERENCES prestadores (id) ON DELETE CASCADE,
  CONSTRAINT fk_ps_servicio FOREIGN KEY (servicio_id)
    REFERENCES servicios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. HORARIOS: cuándo trabaja cada prestador
-- dia_semana: 0=lunes, 1=martes ... 6=domingo (igual que weekday() de Python)
-- Sin fila para un día = descansa
CREATE TABLE horarios (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  prestador_id INT UNSIGNED NOT NULL,
  dia_semana   TINYINT UNSIGNED NOT NULL,
  hora_inicio  TIME NOT NULL,
  hora_fin     TIME NOT NULL,
  PRIMARY KEY (id),
  KEY idx_horarios_prestador (prestador_id, dia_semana),
  CONSTRAINT fk_horarios_prestador FOREIGN KEY (prestador_id)
    REFERENCES prestadores (id) ON DELETE CASCADE,
  CONSTRAINT ck_horarios_dia  CHECK (dia_semana BETWEEN 0 AND 6),
  CONSTRAINT ck_horarios_hora CHECK (hora_fin > hora_inicio)
) ENGINE=InnoDB;

-- 7. BLOQUEOS: excepciones (salidas, vacaciones, descansos)
CREATE TABLE bloqueos (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  prestador_id INT UNSIGNED NOT NULL,
  inicio       DATETIME NOT NULL,
  fin          DATETIME NOT NULL,
  motivo       VARCHAR(120) NULL,
  PRIMARY KEY (id),
  KEY idx_bloqueos_prestador (prestador_id, inicio),
  CONSTRAINT fk_bloqueos_prestador FOREIGN KEY (prestador_id)
    REFERENCES prestadores (id) ON DELETE CASCADE,
  CONSTRAINT ck_bloqueos_rango CHECK (fin > inicio)
) ENGINE=InnoDB;

-- 8. CITAS
-- hora_activa solo tiene valor si la cita está activa. Así el UNIQUE evita
-- citas dobles, pero una hora cancelada se puede volver a reservar.
CREATE TABLE citas (
  id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id           INT UNSIGNED NOT NULL,
  prestador_id         INT UNSIGNED NOT NULL,
  servicio_id          INT UNSIGNED NOT NULL,
  cliente_nombre       VARCHAR(80) NOT NULL,
  cliente_telefono     VARCHAR(15) NOT NULL,
  fecha                DATE NOT NULL,
  hora_inicio          TIME NOT NULL,
  hora_fin             TIME NOT NULL,
  estado               ENUM('activa','cancelada','no_llego','completada')
                       NOT NULL DEFAULT 'activa',
  token                CHAR(32) NOT NULL,             -- enlace de cancelar/reprogramar
  recordatorio_enviado TINYINT(1) NOT NULL DEFAULT 0,
  creada_en            TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  hora_activa TIME GENERATED ALWAYS AS
    (IF(estado = 'activa', hora_inicio, NULL)) STORED,
  PRIMARY KEY (id),
  UNIQUE KEY uq_citas_token (token),
  UNIQUE KEY uq_citas_slot (prestador_id, fecha, hora_activa),
  KEY idx_citas_negocio_fecha (negocio_id, fecha),
  KEY idx_citas_prestador_fecha (prestador_id, fecha),
  KEY idx_citas_telefono (cliente_telefono),
  CONSTRAINT fk_citas_negocio   FOREIGN KEY (negocio_id)   REFERENCES negocios (id),
  CONSTRAINT fk_citas_prestador FOREIGN KEY (prestador_id) REFERENCES prestadores (id),
  CONSTRAINT fk_citas_servicio  FOREIGN KEY (servicio_id)  REFERENCES servicios (id),
  CONSTRAINT ck_citas_hora CHECK (hora_fin > hora_inicio)
) ENGINE=InnoDB;

-- =====================================================
-- DATOS DE PRUEBA (borra esta sección en producción)
-- =====================================================
INSERT INTO negocios (nombre, slug, tipo, whatsapp, mensaje_bienvenida)
VALUES ('Barbería El Filo', 'elfilo', 'barberia', '522281234567', 'Agenda tu cita en 1 minuto');

SET @n = LAST_INSERT_ID();

-- El hash real lo genera FastAPI con bcrypt; este es solo un marcador
INSERT INTO usuarios (negocio_id, email, password_hash, rol)
VALUES (NULL, 'admin@test.local', 'CAMBIAR_POR_HASH_BCRYPT', 'admin'),
       (@n,   'dueno@elfilo.test', 'CAMBIAR_POR_HASH_BCRYPT', 'dueno');

INSERT INTO prestadores (negocio_id, nombre) VALUES (@n, 'Luis'), (@n, 'Mario');
SET @luis = (SELECT id FROM prestadores WHERE nombre='Luis' AND negocio_id=@n);
SET @mario = (SELECT id FROM prestadores WHERE nombre='Mario' AND negocio_id=@n);

INSERT INTO servicios (negocio_id, nombre, precio, duracion_min) VALUES
  (@n, 'Corte', 150, 30), (@n, 'Barba', 100, 30), (@n, 'Corte + barba', 220, 60);
SET @corte = (SELECT id FROM servicios WHERE nombre='Corte' AND negocio_id=@n);
SET @barba = (SELECT id FROM servicios WHERE nombre='Barba' AND negocio_id=@n);
SET @combo = (SELECT id FROM servicios WHERE nombre='Corte + barba' AND negocio_id=@n);

INSERT INTO prestador_servicios VALUES
  (@luis,@corte),(@luis,@barba),(@luis,@combo),(@mario,@corte);

-- Lunes a viernes (0-4) y domingo (6) de 3 pm a 11 pm; sábado descansa
INSERT INTO horarios (prestador_id, dia_semana, hora_inicio, hora_fin)
SELECT p.id, d.dia, '15:00:00', '23:00:00'
FROM (SELECT @luis AS id UNION SELECT @mario) p
CROSS JOIN (SELECT 0 AS dia UNION SELECT 1 UNION SELECT 2 UNION SELECT 3
            UNION SELECT 4 UNION SELECT 6) d;

INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre,
                   cliente_telefono, fecha, hora_inicio, hora_fin, token)
VALUES (@n, @luis, @corte, 'Cliente Prueba', '2281112233',
        DATE_ADD(CURDATE(), INTERVAL 1 DAY), '17:00:00', '17:30:00',
        REPLACE(UUID(), '-', ''));

-- =====================================================
-- PRUEBAS RÁPIDAS (ejecútalas una por una)
-- =====================================================
-- 1) Debe FALLAR (cita doble, mismo prestador, fecha y hora):
-- INSERT INTO citas (negocio_id, prestador_id, servicio_id, cliente_nombre,
--   cliente_telefono, fecha, hora_inicio, hora_fin, token)
-- VALUES (@n, @luis, @corte, 'Otro', '2289998877',
--   DATE_ADD(CURDATE(), INTERVAL 1 DAY), '17:00:00', '17:30:00', REPLACE(UUID(),'-',''));

-- 2) Cancelar y volver a reservar esa hora SÍ debe funcionar:
-- UPDATE citas SET estado='cancelada' WHERE cliente_nombre='Cliente Prueba';
-- (repite el INSERT de arriba y ahora debe pasar)

-- 3) Ver todo:
-- SHOW TABLES;
-- SELECT * FROM citas;
