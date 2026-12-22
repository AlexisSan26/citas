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
