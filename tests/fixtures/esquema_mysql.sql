-- Esquema inicial desechable para las pruebas. Refleja el modelo hasta 018.
-- GitHub Actions también prueba el esquema creado por las migraciones.

CREATE TABLE negocios (
  id                 INT UNSIGNED NOT NULL AUTO_INCREMENT,
  nombre             VARCHAR(120) NOT NULL,
  slug               VARCHAR(60)  NOT NULL,
  tipo               ENUM('barberia','unas','otro') NOT NULL DEFAULT 'barberia',
  whatsapp           VARCHAR(15)  NULL,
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
  vence_el           DATE         NULL,
  plan ENUM('prueba','pagado') NOT NULL DEFAULT 'pagado',
  creado_en          TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_negocios_slug (slug),
  UNIQUE KEY uq_negocios_whatsapp (whatsapp)
) ENGINE=InnoDB;

CREATE TABLE usuarios (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id    INT UNSIGNED NULL,
  email         VARCHAR(150) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  rol           ENUM('admin','dueno','prestador') NOT NULL DEFAULT 'dueno',
  google_sub VARCHAR(255) NULL,
  token_version INT NOT NULL DEFAULT 0,
  activo        TINYINT(1)   NOT NULL DEFAULT 1,
  creado_en     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  aviso_version VARCHAR(32) NULL,
  aviso_aceptado_utc DATETIME NULL,
  invitacion_hash BINARY(32) NULL,
  invitacion_vence_utc DATETIME NULL,
  UNIQUE KEY uq_usuarios_invitacion (invitacion_hash),
  PRIMARY KEY (id),
  UNIQUE KEY uq_usuarios_email (email),
  CONSTRAINT fk_usuarios_negocio FOREIGN KEY (negocio_id)
    REFERENCES negocios (id) ON DELETE CASCADE,
  UNIQUE KEY uq_usuarios_google (google_sub),
  UNIQUE KEY uq_usuarios_negocio_id (negocio_id, id)
) ENGINE=InnoDB;

CREATE TABLE prestadores (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id INT UNSIGNED NOT NULL,
  nombre     VARCHAR(80)  NOT NULL,
  activo     TINYINT(1)   NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  KEY idx_prestadores_negocio (negocio_id),
  CONSTRAINT fk_prestadores_negocio FOREIGN KEY (negocio_id)
    REFERENCES negocios (id) ON DELETE CASCADE,
  UNIQUE KEY uq_prestadores_negocio_id (negocio_id, id)
) ENGINE=InnoDB;

CREATE TABLE servicios (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id   INT UNSIGNED NOT NULL,
  padre_id INT UNSIGNED NULL,
  nombre       VARCHAR(80)  NOT NULL,
  precio       DECIMAL(8,2) NOT NULL DEFAULT 0,
  duracion_min SMALLINT UNSIGNED NOT NULL DEFAULT 30,
  activo       TINYINT(1)   NOT NULL DEFAULT 1,
  PRIMARY KEY (id),
  KEY idx_servicios_negocio (negocio_id),
  CONSTRAINT fk_servicios_negocio FOREIGN KEY (negocio_id)
    REFERENCES negocios (id) ON DELETE CASCADE,
  UNIQUE KEY uq_servicios_negocio_id (negocio_id, id),
  KEY idx_servicios_padre (negocio_id, padre_id),
  CONSTRAINT fk_servicios_padre FOREIGN KEY (negocio_id, padre_id) REFERENCES servicios (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT ck_servicios_precio CHECK (precio BETWEEN 0 AND 99999),
  CONSTRAINT ck_servicios_duracion CHECK (duracion_min BETWEEN 5 AND 480 AND MOD(duracion_min, 5) = 0)
) ENGINE=InnoDB;

CREATE TABLE prestador_servicios (
  prestador_id INT UNSIGNED NOT NULL,
  negocio_id INT UNSIGNED NOT NULL,
  servicio_id  INT UNSIGNED NOT NULL,
  PRIMARY KEY (prestador_id, servicio_id),
  CONSTRAINT fk_ps_prestador FOREIGN KEY (prestador_id)
    REFERENCES prestadores (id) ON DELETE CASCADE,
  CONSTRAINT fk_ps_servicio FOREIGN KEY (servicio_id)
    REFERENCES servicios (id) ON DELETE CASCADE,
  KEY idx_ps_negocio_servicio (negocio_id, servicio_id),
  CONSTRAINT fk_ps_negocio_prestador FOREIGN KEY (negocio_id, prestador_id) REFERENCES prestadores (negocio_id, id) ON DELETE CASCADE,
  CONSTRAINT fk_ps_negocio_servicio FOREIGN KEY (negocio_id, servicio_id) REFERENCES servicios (negocio_id, id) ON DELETE CASCADE
) ENGINE=InnoDB;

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

CREATE TABLE citas (
  id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id           INT UNSIGNED NOT NULL,
  prestador_id         INT UNSIGNED NOT NULL,
  servicio_id          INT UNSIGNED NOT NULL,
  precio DECIMAL(10,2) NOT NULL,
  servicio_nombre      VARCHAR(80) NULL,
  prestador_nombre     VARCHAR(80) NULL,
  cliente_nombre       VARCHAR(80) NOT NULL,
  cliente_telefono     VARCHAR(15) NOT NULL,
  fecha                DATE NOT NULL,
  hora_inicio          TIME NOT NULL,
  hora_fin             TIME NOT NULL,
  estado               ENUM('activa','cancelada','no_llego','completada')
                       NOT NULL DEFAULT 'activa',
  token                CHAR(32) NOT NULL,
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
  CONSTRAINT ck_citas_hora CHECK (hora_fin > hora_inicio),
  UNIQUE KEY uq_citas_negocio_id (negocio_id, id),
  KEY idx_citas_negocio_telefono_estado_fecha_hora (negocio_id, cliente_telefono, estado, fecha, hora_inicio),
  CONSTRAINT ck_citas_precio CHECK (precio >= 0),
  CONSTRAINT fk_citas_negocio_prestador FOREIGN KEY (negocio_id, prestador_id) REFERENCES prestadores (negocio_id, id),
  CONSTRAINT fk_citas_negocio_servicio FOREIGN KEY (negocio_id, servicio_id) REFERENCES servicios (negocio_id, id)
) ENGINE=InnoDB;

CREATE TABLE imagenes (
  negocio_id     INT UNSIGNED NOT NULL,
  tipo           ENUM('logo','portada') NOT NULL,
  mime           VARCHAR(30) NOT NULL,
  datos          MEDIUMBLOB NOT NULL,
  actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (negocio_id, tipo),
  CONSTRAINT fk_imagenes_negocio FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE push_suscripciones (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id  INT UNSIGNED NOT NULL,
  usuario_id  INT UNSIGNED NOT NULL,
  endpoint    VARCHAR(500) NOT NULL,
  p256dh      VARCHAR(255) NOT NULL,
  auth        VARCHAR(100) NOT NULL,
  creada_en   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_push_endpoint (endpoint),
  KEY idx_push_negocio (negocio_id),
  CONSTRAINT fk_push_negocio FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE,
  CONSTRAINT fk_push_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  KEY idx_push_negocio_usuario (negocio_id, usuario_id),
  CONSTRAINT fk_push_negocio_usuario FOREIGN KEY (negocio_id, usuario_id) REFERENCES usuarios (negocio_id, id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE telefonos_bloqueados (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id  INT UNSIGNED NOT NULL,
  telefono    CHAR(10) NOT NULL,
  motivo      VARCHAR(120) NULL,
  creado_en   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_bloqueado_negocio_tel (negocio_id, telefono),
  CONSTRAINT fk_bloqueado_negocio FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE servicio_extras (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id INT UNSIGNED NOT NULL,
  servicio_id INT UNSIGNED NOT NULL,
  nombre VARCHAR(80) NOT NULL,
  precio DECIMAL(8,2) NOT NULL DEFAULT 0,
  duracion_min SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  activo TINYINT(1) NOT NULL DEFAULT 1,
  orden SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_servicio_extras_negocio_id (negocio_id, id),
  KEY idx_servicio_extras_servicio (negocio_id, servicio_id, activo, orden),
  CONSTRAINT fk_servicio_extras_negocio
    FOREIGN KEY (negocio_id) REFERENCES negocios (id) ON DELETE CASCADE,
  CONSTRAINT fk_servicio_extras_servicio
    FOREIGN KEY (negocio_id, servicio_id)
    REFERENCES servicios (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT ck_servicio_extras_precio CHECK (precio >= 0),
  CONSTRAINT ck_servicio_extras_duracion CHECK (duracion_min BETWEEN 0 AND 480),
  CONSTRAINT ck_servicio_extras_precio_max CHECK (precio <= 99999),
  CONSTRAINT ck_servicio_extras_duracion_paso CHECK (MOD(duracion_min, 5) = 0)
) ENGINE=InnoDB;

CREATE TABLE cita_extras (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  negocio_id INT UNSIGNED NOT NULL,
  cita_id BIGINT UNSIGNED NOT NULL,
  extra_id INT UNSIGNED NULL,
  nombre VARCHAR(80) NOT NULL,
  precio DECIMAL(8,2) NOT NULL,
  duracion_min SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  KEY idx_cita_extras_cita (negocio_id, cita_id),
  CONSTRAINT fk_cita_extras_cita
    FOREIGN KEY (negocio_id, cita_id)
    REFERENCES citas (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT fk_cita_extras_extra
    FOREIGN KEY (negocio_id, extra_id)
    REFERENCES servicio_extras (negocio_id, id) ON DELETE RESTRICT,
  CONSTRAINT ck_cita_extras_precio CHECK (precio >= 0),
  CONSTRAINT ck_cita_extras_duracion CHECK (duracion_min BETWEEN 0 AND 480),
  CONSTRAINT ck_cita_extras_precio_max CHECK (precio <= 99999),
  CONSTRAINT ck_cita_extras_duracion_paso CHECK (MOD(duracion_min, 5) = 0)
) ENGINE=InnoDB;

CREATE TABLE sesiones_revocadas (
  usuario_id INT UNSIGNED NOT NULL,
  sesion VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  expira BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (usuario_id, sesion),
  KEY idx_revocadas_expira (expira),
  CONSTRAINT fk_revocadas_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE movimientos_cita (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  negocio_id INT UNSIGNED NOT NULL,
  cita_id BIGINT UNSIGNED NOT NULL,
  fecha_anterior DATE NOT NULL,
  hora_anterior TIME NOT NULL,
  fecha_nueva DATE NOT NULL,
  hora_nueva TIME NOT NULL,
  origen ENUM('panel','cliente') NOT NULL,
  creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_movimientos_cita (negocio_id, cita_id, id),
  CONSTRAINT fk_movimientos_cita FOREIGN KEY (negocio_id, cita_id)
    REFERENCES citas (negocio_id, id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE intentos_reserva (
  negocio_id INT UNSIGNED NOT NULL,
  intento BINARY(32) NOT NULL,
  solicitud BINARY(32) NOT NULL,
  token_huella BINARY(32) NOT NULL,
  cita_id BIGINT UNSIGNED NOT NULL,
  vence_utc DATETIME NOT NULL,
  PRIMARY KEY (negocio_id, intento),
  CONSTRAINT fk_intentos_cita FOREIGN KEY (negocio_id, cita_id)
    REFERENCES citas (negocio_id, id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE recuperacion_dueno (
  usuario_id INT UNSIGNED PRIMARY KEY,
  huella BINARY(32) NOT NULL UNIQUE,
  version_sesion INT UNSIGNED NOT NULL,
  vence_utc DATETIME NOT NULL,
  CONSTRAINT fk_recuperacion_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE factor_admin (
  usuario_id INT UNSIGNED PRIMARY KEY,
  secreto VARBINARY(255) NOT NULL,
  ultimo_paso BIGINT UNSIGNED NOT NULL,
  respaldos JSON NOT NULL,
  CONSTRAINT fk_factor_admin FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE limites_acceso (
  clave BINARY(32) PRIMARY KEY,
  cantidad INT UNSIGNED NOT NULL,
  vence BIGINT UNSIGNED NOT NULL,
  esperar_hasta BIGINT UNSIGNED NOT NULL DEFAULT 0,
  KEY idx_limites_vence (vence)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
-- Conservar la publicación de los negocios anteriores sin atribuirles una fecha desconocida.
ALTER TABLE negocios
    ADD COLUMN publicado TINYINT(1) NOT NULL DEFAULT 1,
    ADD COLUMN publicado_el DATE NULL;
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
CREATE TABLE clics_portada (
    accion ENUM('probar','demo') NOT NULL PRIMARY KEY,
    total BIGINT UNSIGNED NOT NULL DEFAULT 0
) ENGINE=InnoDB;

CREATE TABLE primeras_reservas (
    negocio_id INT UNSIGNED NOT NULL PRIMARY KEY,
    fecha DATE NOT NULL,
    CONSTRAINT fk_primera_reserva FOREIGN KEY (negocio_id) REFERENCES negocios(id)
) ENGINE=InnoDB;
-- Conservar fechas y horas locales. Las suscripciones siguen el calendario del centro.
ALTER TABLE negocios
    ADD COLUMN zona_horaria VARCHAR(64) NOT NULL DEFAULT 'America/Mexico_City';
-- Los recibos previos conservan NULL. No se atribuyen aceptaciones retroactivas.
ALTER TABLE cobros
    ADD COLUMN metodo ENUM('transferencia','mercado_pago') NULL,
    ADD COLUMN oferta_version VARCHAR(32) NULL,
    ADD COLUMN folio_aceptacion VARCHAR(64) NULL,
    ADD COLUMN verificado_utc DATETIME NULL;
-- Sin registrar lecturas ni aceptaciones retrospectivas.
CREATE TABLE condiciones_usuario (
    usuario_id INT UNSIGNED NOT NULL,
    version VARCHAR(32) NOT NULL,
    accion ENUM('lectura','aceptacion') NOT NULL,
    origen ENUM('registro','invitacion','panel') NOT NULL,
    fecha_utc DATETIME NOT NULL,
    PRIMARY KEY (usuario_id, version),
    CONSTRAINT fk_condiciones_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB;
