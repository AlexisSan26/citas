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

1. Completar la matriz de pruebas de acceso cruzado por negocio para todos los endpoints, incluidos variantes y extras; las FK compuestas y las validaciones existentes reducen el riesgo, pero no sustituyen la cobertura endpoint por endpoint.
2. Mantener seguimiento de la integridad compuesta ya incorporada en la migración 008 y aplicada manualmente en Aiven; revisar cualquier relación nueva antes de comercializar.
3. La carga de imágenes ya decodifica y normaliza con Pillow, limita dimensiones/píxeles y elimina metadatos; mantener pruebas de regresión y revisar límites según uso real.
4. Evaluar CSP, HSTS, frame-ancestors y políticas compatibles con Google Identity, fuentes externas y Pages.
5. Medir el pool por worker y limitar conexiones totales frente a la cuota real de Aiven.
6. Decidir límites distribuidos de rate limiting según el número de instancias y el proxy de confianza.
7. Definir política de expiración, renovación y cierre de sesiones.
8. Revisar la protección de endpoints públicos contra abuso y automatización.
9. Ampliar pruebas de concurrencia a operaciones combinadas del panel, cambios de catálogo, fallos y deadlocks; CI ya ejecuta pruebas de concurrencia de reservas, cancelación, reprogramación, horarios, prestadores y catálogo sobre MySQL 8.
10. Confirmar configuración/retención de respaldos de Aiven y ejecutar una restauración controlada en una instancia aislada; ambos puntos siguen sin evidencia.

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

**Estado comunicado por el usuario (22-dic-2026):** las migraciones 008 y 009 ya fueron
aplicadas manualmente en Aiven; `COTIZACION_SECRET` fue configurada en Render y el
usuario confirmó un despliegue correcto y una reserva de prueba funcional. No volver a
ejecutar estas migraciones en producción. Para nuevas instalaciones, aplicar las
migraciones en orden y validar las precondiciones antes de cada ejecución.


## Migración 010: WhatsApp único por negocio

En la rama de auditoría se añadió `db/migraciones/010_whatsapp_unico_negocio.sql`.
Cierra una carrera entre registros simultáneos: el backend ya comprobaba si un WhatsApp
estaba ocupado, pero sin índice único MySQL no podía impedir dos altas concurrentes.

El usuario confirmó el 22-dic-2026 que la migración 010 ya fue aplicada manualmente
en Aiven. No volver a ejecutarla. CI valida el índice UNIQUE en el esquema aislado; no
ejecuta migraciones contra Aiven.


## Migración 011: integridad de asignaciones prestador-servicio

La migración `db/migraciones/011_integridad_multi_tenant_asignaciones.sql` agrega
`negocio_id` a `prestador_servicios` y dos claves foráneas compuestas. MySQL podrá
impedir que una relación conecte un prestador de un negocio con un servicio de otro,
incluso si la escritura no pasa por la API.

La migración fue aplicada manualmente en Aiven el 22-dic-2026, según confirmación del
usuario. No volver a ejecutarla. CI no ejecuta migraciones contra Aiven.


## Suscripciones push y aislamiento de propietario

Los endpoints de suscripción push son únicos. El endpoint existente solo puede ser
renovado por el mismo `negocio_id` y `usuario_id`; una cuenta diferente recibe 409.
La ruta no debe reasignar el endpoint ni actualizar llaves de una suscripción ajena.
La prueba automatizada de intento de apropiación debe permanecer en la suite.


## Resiliencia del pool MySQL y errores temporales

La API responde HTTP 503 y `Retry-After: 2` cuando `mysql.connector` informa `PoolError` por agotamiento del pool. La aplicación espera hasta ocho segundos por una conexión antes de rendirse; el pool tiene ocho conexiones por proceso. Antes de aumentar workers o instancias, calcular el total máximo de conexiones y contrastarlo con el límite contratado de Aiven. No interpretar el 503 como fallo de credenciales ni reintentar indefinidamente.

El rate limiting de SlowAPI usa almacenamiento en memoria por proceso: no coordina contadores entre instancias y se reinicia al reiniciar el proceso. Mantenerlo como limitación conocida para la topología actual; antes de escalar horizontalmente, definir almacenamiento compartido y proxy/IP de confianza. No introducir Redis ni cambiar infraestructura sin decisión operativa.

La autenticación consulta MySQL para comprobar usuario, negocio y `token_version` en cada petición autenticada. Esto permite revocación inmediata entre instancias, pero añade una lectura por petición. Los JWT de negocio duran 30 días y los de admin 2 días; antes de comercialización debe definirse política de renovación, sesiones por dispositivo y cierre remoto. La longitud de `SECRET_KEY` inferior a 32 caracteres actualmente genera advertencia; verificar la configuración real y planear rotación antes de convertirlo en bloqueo de arranque.


## Cabeceras HTTP y endurecimiento del navegador

`web/_headers` ya aplica a las páginas estáticas `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: SAMEORIGIN` y `Permissions-Policy` que deshabilita cámara, micrófono y geolocalización. La revisión no encontró CSP ni HSTS configurados. No imponer CSP hasta inventariar orígenes externos e inline scripts/styles de Bootstrap, Google Identity, Google Fonts y Cloudflare Pages Functions, y probar el flujo completo. Añadir HSTS solo tras confirmar HTTPS forzado en todos los dominios públicos y evaluar `includeSubDomains`. Comprobar también cabeceras en respuestas de Pages Functions y en la API alojada en Render.
