# Agenda Ya

Sistema de citas multi-negocio para barberías y salones de uñas. Cada negocio tiene su página pública para agendar (`https://citas.sancodex.com/elfilo`) y su panel (`https://agenda.sancodex.com/elfilo`). El inicio de sesión y el registro están en `agenda.sancodex.com/negocio` y el superadmin en `agenda.sancodex.com/admin`.

- **Backend:** FastAPI (Python 3.12) con `mysql-connector`, en Render.
- **Base de datos:** MySQL 8 (Aiven en producción).
- **Frontend:** HTML, CSS y JavaScript sin build, en Cloudflare Pages (carpeta `web/`), con Pages Functions en `functions/`.

## Estructura

| Ruta | Qué hay |
|---|---|
| `main.py`, `auth.py`, `database.py`, `models.py`, `push.py` | Aplicación FastAPI |
| `routers/` | `publico.py` (clientes), `panel.py` (dueño), `admin.py` (superadmin), `registro.py` (alta con Google) |
| `disponibilidad.py`, `reglas_citas.py`, `cotizaciones.py` | Disponibilidad y reglas compartidas de reserva, catálogo y cotización |
| `db/fase1_citas.sql` | Esquema inicial sin datos. Demostración opcional en `db/demo.sql` |
| `db/migraciones/` | [Inventario generado](docs/migraciones.md) de 001 a 024, en orden |
| `web/` | Páginas, CSS, JS, iconos, `_headers` |
| `functions/` | Pages Functions para el panel, las reservas, las invitaciones, la vista previa al compartir y el manifiesto de cada negocio |
| `tests/` | Pruebas de API, MySQL, JavaScript y navegador |
| `crear_admin.py`, `generar_vapid.py`, `generar_iconos.py` | Scripts de una sola vez |

## Instalación local

1. Crea y activa un entorno virtual, e instala dependencias:
   ```
   python -m venv .venv
   python -m pip install --require-hashes -r requirements.txt
   ```
2. Para una instalación limpia o una actualización desde 014, sigue la [secuencia por entorno](docs/base-de-datos.md#instalación-y-actualización). Para pruebas usa el [esquema desechable](tests/README.md#api-y-mysql).
3. Crea un archivo `.env` en la raíz con `ENV=development`, los datos de tu MySQL local (incluido `DB_PORT`) y los secretos locales de la tabla de abajo. Configura `COTIZACION_SECRET` para probar las cotizaciones y reservas web, incluso sin extras.
4. Si vas a probar avisos push, genera llaves locales una vez y copia las líneas que imprime al `.env`:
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
7. Sirve `web/` en el puerto 5500 o 63342. Por ejemplo, desde la raíz ejecuta `python -m http.server 5500 --bind 127.0.0.1 --directory web`. Abre `http://127.0.0.1:5500/cita.html?n=<slug>` para reservar, `/panel.html` para el dueño y `/admin.html` para superadministración. En este modo la interfaz consulta `http://127.0.0.1:8000` y las rutas amigables las proporciona Cloudflare Pages.

## Variables de entorno

| Variable | Para qué |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | Conexión a MySQL |
| `DB_POOL_SIZE` | Conexiones MySQL por proceso. Predeterminado 8, rango de 1 a 32 |
| `DB_SSL_CA` | Ruta al certificado CA de MySQL, obligatoria fuera de `ENV=development`. Se verifican el certificado y la identidad del servidor |
| `SECRET_KEY` | Firma de las sesiones (JWT). Mínimo 32 caracteres; cambiarla cierra todas las sesiones |
| `COTIZACION_SECRET` | Obligatoria al arrancar fuera de desarrollo. Firma HMAC-SHA256 de cotizaciones, incluso sin extras. Mínimo 32 caracteres aleatorios, independiente de `SECRET_KEY`. |
| `ENV` | `development` habilita `/docs` y los orígenes locales de CORS; cualquier otro valor es producción |
| `ALLOWED_ORIGINS` | Orígenes exactos separados por coma, sin comodines ni rutas. Fuera de desarrollo se exige HTTPS |
| `URL_PUBLICA` | Solo en desarrollo, URL de los recordatorios. En producción siempre se usa `https://citas.sancodex.com` |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Avisos push. `VAPID_SUBJECT` es un `mailto:` de contacto |
| `GOOGLE_CLIENT_ID` | Entrar y registrarse con Google. Tiene un valor por defecto en `auth.py` |
| `TELEFONOS_BLOQUEADOS` | Lista global de números bloqueados, separados por coma (además de los que bloquea cada dueño) |

## Pruebas

La [guía de pruebas](tests/README.md) cubre MySQL 8.4 local desechable, Node y el recorrido opcional en Chromium con API simulada. El workflow de GitHub Actions comprueba sintaxis, ejecuta las suites Python y JavaScript y carga las migraciones únicamente en su contenedor MySQL efímero.

## Documentación

- [Arquitectura, API y flujos de reserva](docs/arquitectura-actual.md)
- [Base de datos, capacidad y restauración](docs/base-de-datos.md)
- [Seguridad, avisos y diagnóstico operativo](docs/seguridad-y-operacion.md)
- [Auditoría y seguimiento de hallazgos](docs/auditoria-integral.md#seguimiento-de-la-rama-de-evolución)
- [Validación del candidato y preparación de la salida](docs/preparacion-produccion.md)

## Despliegue

**Backend (Render, servicio `agenda-ya-api`):** crea un Web Service apuntando a este repo, con el comando de arranque `uvicorn main:app --host 0.0.0.0 --port $PORT` (usa el que tengas configurado en Render) y las variables de la tabla anterior en la sección Environment. El plan Free puede suspender la instancia tras un periodo sin tráfico. Si se utiliza un monitor externo para mantenerla activa, su configuración vive fuera de este repositorio y debe revisarse en el panel del proveedor.

**Frontend (Cloudflare Pages)**. Agrega `agenda.sancodex.com` y `citas.sancodex.com` como dominios personalizados del mismo proyecto con salida `web` y sin comando de build. En Render configura `ALLOWED_ORIGINS=https://agenda.sancodex.com,https://citas.sancodex.com`. En el cliente OAuth de Google autoriza el origen JavaScript `https://agenda.sancodex.com`. La URL de la API se resuelve en `functions/_entorno.js` tanto para Pages Functions como para el navegador mediante `/entorno.js`. El servidor estático de desarrollo usa `web/entorno.js` solo en local.

Para una vista previa aislada, configura en Pages Preview los orígenes HTTPS exactos `PREVIEW_ORIGIN` (frontend) y `API_URL` (API exclusiva con datos sintéticos), sin rutas ni diagonal final. Autoriza únicamente ese frontend en CORS del entorno de pruebas. Un origen desconocido o una configuración incompleta bloquea el acceso.

**Base de datos (Aiven):** las migraciones se corren manualmente, en orden. La aplicación usa un usuario aparte (`citas_app`) que solo toca la base `citas`.

**Verificación previa.** El candidato requiere 024. Compara el destino con `python esquema.py --base "$DB_NAME"` antes de integrar. Fuera de desarrollo, la API comprueba al arrancar los [requisitos mínimos del esquema](docs/base-de-datos.md#compatibilidad-al-arrancar) y advierte de diferencias compatibles. El estado de Aiven requiere una verificación independiente.

**Secreto de cotizaciones:** configurar `COTIZACION_SECRET` antes del arranque en cada entorno fuera de desarrollo. Generarlo localmente con `python -c "import secrets; print(secrets.token_urlsafe(48))"`. No reutilizar `SECRET_KEY`, no compartirlo por chat y no guardarlo en Git ni en el frontend.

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

- [Recuperación por Resend, segundo factor, DNS y orden de despliegue del bloque 4](docs/acceso.md).
- El limitador de intentos usa la dirección entregada por ASGI y guarda contadores compartidos en MySQL. La cadena de proxies de confianza debe volver a validarse si cambia la topología.
- Los números bloqueados por negocio viven en la tabla `telefonos_bloqueados`.
- Las cabeceras de seguridad de las páginas están en `web/_headers`.
