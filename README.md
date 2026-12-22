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
| `db/migraciones/` | Migraciones 001 a 009, se ejecutan en orden |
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
2. En tu MySQL local, ejecuta `db/fase1_citas.sql` y luego cada archivo de `db/migraciones/` en orden (001 a 009).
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
| `DB_SSL_CA` | Ruta al certificado de Aiven (en producción). Si se define, se verifica el servidor |
| `SECRET_KEY` | Firma de las sesiones (JWT). Mínimo 32 caracteres; cambiarla cierra todas las sesiones |
| `COTIZACION_SECRET` | Firma HMAC-SHA256 de las cotizaciones de servicios; secreto aleatorio independiente de `SECRET_KEY`, mínimo 32 caracteres |
| `ENV` | `development` habilita `/docs` y los orígenes locales de CORS; cualquier otro valor es producción |
| `ALLOWED_ORIGINS` | Orígenes permitidos por CORS, separados por coma (por ejemplo la URL de Cloudflare Pages) |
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

**Backend (Render, servicio `agenda-ya-api`):** crea un Web Service apuntando a este repo, con el comando de arranque `uvicorn main:app --host 0.0.0.0 --port $PORT` (usa el que tengas configurado en Render) y las variables de la tabla anterior en la sección Environment. El plan Free se duerme tras 15 minutos sin tráfico.

**Frontend (Cloudflare Pages):** carpeta de salida `web`, sin comando de build. La URL del API está escrita en `web/js/api.js`, en `functions/[slug].js` y en `functions/negocio/[[slug]].js`; si cambia, hay que actualizarla en los tres.

**Base de datos (Aiven):** las migraciones se corren manualmente, en orden. La aplicación usa un usuario aparte (`citas_app`) que solo toca la base `citas`.

**Migraciones 008 y 009:** antes de ejecutarlas, crear un respaldo verificable y revisar las precondiciones indicadas en cada archivo. La migración 008 exige que las consultas de prevalidación devuelvan cero registros. La 009 agrega soporte para variantes, extras y snapshots históricos. Ejecutarlas en una ventana de mantenimiento, después de las migraciones 001-007 y antes de desplegar la versión de la aplicación que depende de ellas. No se ejecutan automáticamente desde CI ni desde el arranque de Render.

**Secreto de cotizaciones:** configurar `COTIZACION_SECRET` en Render antes de habilitar el flujo de variantes y extras. Generarlo localmente con `python -c "import secrets; print(secrets.token_urlsafe(48))"`. No reutilizar `SECRET_KEY`, no compartirlo por chat y no guardarlo en Git ni en el frontend.

**Después de desplegar,** comprueba `GET /salud` (responde `{"estado": "ok"}` si la base conecta) y abre una página pública de un negocio. Comprueba también una reserva con variantes/extras y una reserva sin extras.

## Respaldos

Se hacen con `mysqldump` usando `--hex-blob` (por las imágenes guardadas en la base). En PowerShell usa `--result-file` en lugar de `>`. Los respaldos traen teléfonos de clientes y hashes de contraseñas: guárdalos en `respaldos/` (ya está en `.gitignore`) y nunca los subas al repo. La restauración todavía no se ha probado ni documentado.

## Seguridad y operación

- El limitador de intentos usa la IP real que manda Render y vive en memoria (se reinicia al reiniciar el servidor).
- Si el API pasa a estar detrás de Cloudflare (dominio propio), hay que volver a leer `CF-Connecting-IP` en `_ip_cliente` (`auth.py`).
- Los números bloqueados por negocio viven en la tabla `telefonos_bloqueados`.
- Las cabeceras de seguridad de las páginas están en `web/_headers`.
