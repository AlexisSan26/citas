# Registro de seguridad y operación

## Controles existentes revisados

- JWT HS256 con expiración.
- Comparación de token_version y estado de usuario/negocio en base de datos.
- Rol efectivo consultado desde MySQL.
- Google ID token verificado con Google Auth.
- Hash de contraseña Bcrypt.
- Rate limiting con SlowAPI.
- CORS con allowlist de orígenes.
- SQL parametrizado en los flujos inspeccionados.
- Validación del tenant en las rutas del panel.
- Token aleatorio de cita de 128 bits representado en 32 caracteres hexadecimales.
- Verificación de firmas de imagen y rechazo de SVG.
- Restricción de hosts para endpoints de Web Push.

## Cambios aplicados en evolución-profesional-agenda-ya

- Revocación de JWT consultando MySQL en cada petición autenticada, sin caché local por proceso.
- Health check sin exposición de métricas comerciales.
- Eliminación de cachetools, al dejar de ser necesaria.

## Pendientes antes de comercialización

1. Auditar todos los endpoints con pruebas de acceso cruzado por negocio, incluidos nuevos recursos de variantes y extras.
2. Añadir integridad compuesta para negocio/servicio/prestador/cita y revisar las restricciones existentes antes de migrar.
3. Decodificar y normalizar imágenes; imponer límites de dimensiones y número de píxeles.
4. Evaluar CSP, HSTS, frame-ancestors y políticas compatibles con Google Identity, fuentes externas y Pages.
5. Medir el pool por worker y limitar conexiones totales frente a la cuota real de Aiven.
6. Decidir límites distribuidos de rate limiting según el número de instancias y el proxy de confianza.
7. Definir política de expiración, renovación y cierre de sesiones.
8. Revisar la protección de endpoints públicos contra abuso y automatización.
9. Probar concurrencia de reserva/reprogramación/edición de horario con MySQL 8 real de test.
10. Probar respaldos y restauración fuera de producción.

## Reglas de operación

- No almacenar secretos en el repositorio.
- No compartir credenciales de Aiven, Render ni Cloudflare.
- No ejecutar migraciones desde CI.
- No ejecutar pruebas contra Aiven.
- Toda migración nueva debe tener precondiciones, impacto, rollback/recuperación y verificación posterior.
- No declarar seguridad certificada sin pruebas y revisión independiente.


## Cotizaciones de servicios (migración 009)

La selección de variantes y extras se calcula en el backend. Los endpoints de cotización
firman un token HMAC-SHA256 con vigencia de 30 minutos; el navegador no puede modificar
el precio ni la duración sin invalidar la firma. Al confirmar la reserva, el backend vuelve
a consultar el catálogo dentro de la transacción y rechaza la cotización si cambiaron los
importes o la duración.

Configurar en el entorno del backend (Render) la variable **`COTIZACION_SECRET`** con
un secreto aleatorio de al menos 32 caracteres. Generar uno localmente, sin subirlo al
repositorio, por ejemplo:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

No reutilizar `SECRET_KEY`, no poner el valor en el frontend ni en GitHub. Sin esta
variable, las solicitudes de cotización devuelven 503; las reservas antiguas sin extras
siguen usando el flujo compatible.

Antes de publicar esta versión, ejecutar manualmente en Aiven y en horario de mantenimiento
`db/migraciones/009_servicios_variantes_extras.sql` después de las migraciones 001-008.
La migración no forma parte de este commit como ejecución automática y no se ha aplicado
a la base de producción.
