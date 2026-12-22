# Agenda Ya

Sistema de citas multi-negocio para barberías y salones de uñas. Cada negocio tiene su página pública para agendar (`/elfilo`), un panel para el dueño (`/negocio/elfilo`) y hay un superadmin (`/admin`).

- **Backend:** FastAPI (Python 3.12) con `mysql-connector`, en Render.
- **Base de datos:** MySQL 8 (Aiven en producción).
- **Frontend:** HTML, CSS y JavaScript sin build, en Cloudflare Pages (carpeta `web/`), con dos Pages Functions en `functions/`.

## Estructura

| Ruta | Qué hay |
|---|---|
| `main.py`, `auth.py`, `database.py`, `models.py`, `push.py` | Aplicación FastAPI |
| `routers/` | `publico.py` (clientes), `panel.py` (dueño), `admin.py` (superadmin), `registro.py` (alta con Google) |
| `db/fase1_citas.sql` | Esquema inicial y datos de prueba |
| `db/migraciones/` | Migraciones 001 a 014, se ejecutan en orden |
| `web/` | Páginas, CSS, JS, iconos, `_headers` |
| `functions/` | Pages Functions: `[slug].js` (dirección corta y vista previa al compartir) y `negocio/[[slug]].js` (panel y manifiesto por negocio) |
| `tests/` | Pruebas con pytest (ver `tests/README.md`) |
| `crear_admin.py`, `generar_vapid.py`, `generar_iconos.py` | Scripts de una sola vez |

## Instalación local

1. Crea y activa un entorno virtual, e instala dependencias:
   ```
   python -m venv .venv
   pip install -r requirements.txt
   ```
2. En tu MySQL local, ejecuta `db/fase1_citas.sql` y luego cada archivo de `db/migraciones/` en orden (001 a 014).
3. Crea un archivo `.env` en la raíz (no se sube al repo) con las variables de la tabla de abajo.
4. Genera las llaves de avisos push (una sola vez) y copia las líneas que imprime al `.env`:
   ```
   python generar_vapid.py
   ```
5. Crea tu usuario superadmin:
   ```
   python crear_admin.py
   ```
6. Arranca el backend:
   ```
   uvicorn main:app --reload
   ```
   Queda en `http://127.0.0.1:8000`.
7. Sirve la carpeta `web/` con cualquier servidor estático (por ejemplo Live Server en el puerto 5500 o el servidor de PyCharm en el 63342). En `localhost` el frontend llama solo a `http://127.0.0.1:8000`. Las Pages Functions (`/elfilo`, `/negocio/elfilo`) solo existen en Cloudflare, así que en local abre las páginas por su archivo (`cita.html`, `panel.html`, `admin.html`).

## Variables de entorno

| Variable | Para qué |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | Conexión a MySQL |
| `DB_POOL_SIZE` | Conexiones MySQL por proceso. Predeterminado 8, rango de 1 a 32 |
| `DB_SSL_CA` | Ruta al certificado CA de MySQL, obligatoria fuera de `ENV=development`. Se verifican el certificado y la identidad del servidor |
| `SECRET_KEY` | Firma de las sesiones (JWT). Mínimo 32 caracteres; cambiarla cierra todas las sesiones |
| `COTIZACION_SECRET` | Firma HMAC-SHA256 de las cotizaciones de servicios; secreto aleatorio independiente de `SECRET_KEY`, mínimo 32 caracteres |
| `ENV` | `development` habilita `/docs` y los orígenes locales de CORS; cualquier otro valor es producción |
| `ALLOWED_ORIGINS` | Orígenes exactos separados por coma, sin comodines ni rutas. Fuera de desarrollo se exige HTTPS |
| `URL_PUBLICA` | URL pública del frontend, para armar los enlaces de los recordatorios |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Avisos push. `VAPID_SUBJECT` es un `mailto:` de contacto |
| `GOOGLE_CLIENT_ID` | Entrar y registrarse con Google. Tiene un valor por defecto en `auth.py` |
| `TELEFONOS_BLOQUEADOS` | Lista global de números bloqueados, separados por coma (además de los que bloquea cada dueño) |

## Pruebas

Corren contra un MySQL **local** y se niegan a correr contra Aiven. Pasos y variables en `tests/README.md`. En GitHub corren solas en cada push y pull request (`.github/workflows/pruebas.yml`).

```
pytest tests/ -v
```

## Despliegue

**Backend (Render, servicio `agenda-ya-api`):** crea un Web Service apuntando a este repo, con el comando de arranque `uvicorn main:app --host 0.0.0.0 --port $PORT` (usa el que tengas configurado en Render) y las variables de la tabla anterior en la sección Environment. El plan Free puede suspender la instancia tras un periodo sin tráfico. Si se utiliza un monitor externo para mantenerla activa, su configuración vive fuera de este repositorio y debe revisarse en el panel del proveedor.

**Frontend (Cloudflare Pages):** carpeta de salida `web`, sin comando de build. La URL del API está escrita en `web/js/api.js`, en `functions/[slug].js` y en `functions/negocio/[[slug]].js`; si cambia, hay que actualizarla en los tres.

**Base de datos (Aiven):** las migraciones se corren manualmente, en orden. La aplicación usa un usuario aparte (`citas_app`) que solo toca la base `citas`.

**Migraciones 008 a 013:** agregan integridad multi-tenant de citas, variantes/extras, WhatsApp único, integridad de asignaciones, restricciones de precios/duraciones e índice para el límite de citas por cliente. La [migración 014](docs/base-de-datos.md#migración-014-de-suscripciones-push) añade integridad de negocio y usuario en suscripciones push. En producción, el propietario confirmó que 008 a 013 ya fueron aplicadas manualmente en Aiven; no volver a ejecutarlas. CI carga el esquema en un MySQL aislado y nunca ejecuta migraciones en Aiven. No se ejecutan automáticamente desde CI ni desde el arranque de Render.

**Secreto de cotizaciones:** configurar `COTIZACION_SECRET` en Render antes de habilitar el flujo de variantes y extras. Generarlo localmente con `python -c "import secrets; print(secrets.token_urlsafe(48))"`. No reutilizar `SECRET_KEY`, no compartirlo por chat y no guardarlo en Git ni en el frontend.

**Después de desplegar,** comprueba `GET /salud` (responde `{"estado": "ok"}` si la base conecta) y abre una página pública de un negocio. Comprueba también una reserva con variantes/extras y una reserva sin extras.

## Operación y health checks

- `GET /` confirma que el proceso HTTP responde; no valida dependencias.
- `GET /salud` comprueba además una conexión MySQL con `SELECT 1`; puede responder 503 si Aiven no está disponible aunque FastAPI siga vivo.
- El pool MySQL tiene 8 conexiones por proceso por defecto y espera hasta 8 segundos por una conexión libre. Antes de aumentar workers o instancias, calcular el total máximo contra el límite contratado de Aiven.
- No hay manifiesto Render ni configuración Cloudflare versionada en este repositorio; los valores de servicio, health check, variables y monitores externos deben verificarse en sus respectivos paneles.
- Las Pages Functions esperan hasta 8 segundos al consultar la API para generar metadatos sociales o manifiestos dinámicos; si la API no responde, entregan una respuesta genérica.
- Un monitor externo/keep-alive no sustituye alertas de disponibilidad, errores ni saturación.

## Respaldos

Se hacen con `mysqldump` usando `--hex-blob` (por las imágenes guardadas en la base). En PowerShell usa `--result-file` en lugar de `>`. Los respaldos traen teléfonos de clientes y hashes de contraseñas: guárdalos en `respaldos/` (ya está en `.gitignore`) y nunca los subas al repo. Consulta el [procedimiento de restauración aislada](docs/base-de-datos.md#respaldos-y-restauración). La restauración de un respaldo real sigue pendiente de verificación.

## Seguridad y operación

- El limitador de intentos usa la IP real que manda Render y vive en memoria (se reinicia al reiniciar el servidor).
- Si el API pasa a estar detrás de Cloudflare (dominio propio), hay que volver a leer `CF-Connecting-IP` en `_ip_cliente` (`auth.py`).
- Los números bloqueados por negocio viven en la tabla `telefonos_bloqueados`.
- Las cabeceras de seguridad de las páginas están en `web/_headers`.
