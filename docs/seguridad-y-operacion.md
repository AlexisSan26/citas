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


## Rate limiting y protección contra abuso

El backend usa SlowAPI con un límite general de 300 solicitudes por minuto y límites más estrictos en rutas sensibles: inicio de sesión y Google (10/minuto), cambio de contraseña (5/minuto), alta de negocio (5/día), cotizaciones (30/minuto), consulta de disponibilidad (60/minuto), creación de citas (10/minuto y 20/día por IP y negocio), y operaciones de cita mediante token (10–60/minuto según la operación). Las rutas de imagen e icono tienen límites específicos.

La clave de limitación se obtiene de la IP que recibe ASGI mediante request.client; no se confía en CF-Connecting-IP porque el API se consume directamente en Render y ese encabezado sería falsificable si el servicio no está detrás de Cloudflare. Existe una prueba automatizada que verifica que el encabezado no altera la IP calculada.

**Limitación de arquitectura:** SlowAPI conserva los contadores en memoria por proceso. Reiniciar el proceso reinicia los contadores y dos instancias no comparten el mismo límite. Por ello, los límites actuales son una defensa básica para la topología actual, no una cuota global resistente a escalado horizontal. Antes de habilitar varias instancias, definir almacenamiento compartido, estrategia de IP real según el proxy efectivo y límites por identidad además de IP. No se agregó Redis ni se cambió infraestructura en esta auditoría.

## Revisión de claims JWT y permisos

La autorización toma el rol efectivo de la base de datos y comprueba en cada petición que el id_negocio del token coincide con el del usuario. Los claims rol e id_negocio no deben ser fuentes autónomas de autorización. Se añadieron pruebas que alteran un JWT válido firmado para intentar elevar un dueño a admin y para cambiarlo a otro negocio; ambas solicitudes deben rechazarse. La validación CI de esas pruebas se debe comprobar antes de integrar.


## Cabeceras de seguridad de la API

La API FastAPI agrega a las respuestas normales y de error: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY` y `Permissions-Policy: camera=(), microphone=(), geolocation=()`. Se añadieron pruebas para verificar que las cabeceras aparezcan tanto en una respuesta 200 como en un 404.

No se agregó HSTS desde la aplicación ni CSP global: HSTS debe establecerse en la capa HTTPS una vez verificado el comportamiento de todos los dominios y subdominios; CSP requiere separar la API JSON del frontend y validar los recursos que carga Cloudflare Pages. Las páginas estáticas conservan su archivo `web/_headers`.


## Verificación de CORS y cabeceras de la API

La suite de CI comprueba que el preflight CORS desde un origen permitido devuelve el origen exacto configurado y que un origen no permitido recibe rechazo sin `Access-Control-Allow-Origin`. También comprueba que las respuestas normales y 404 de FastAPI incluyen las cabeceras defensivas descritas arriba. El run `51065466309` terminó con **151 pruebas aprobadas y 2 advertencias**.

Estas pruebas se ejecutan contra la configuración aislada de CI. Antes de integrar, todavía debe verificarse la lista de orígenes de producción y comprobarse el comportamiento de las Pages Functions y dominios públicos desde navegador. CSP/HSTS permanecen pendientes de una evaluación de compatibilidad y HTTPS; no se deben activar a ciegas.


## Enlaces públicos de cita y protección de tokens

Los enlaces de «Mi cita» contienen un token aleatorio de 128 bits que funciona como
credencial bearer. No se debe compartir públicamente: cualquier persona que obtenga
el enlace puede consultar el resumen de la cita y, si sigue activa y no ha comenzado,
cancelarla o reprogramarla. La API omite el teléfono del cliente.

Las respuestas de la API para `/cita/{token}` se marcan como privadas, no almacenables,
no indexables y con `Referrer-Policy: no-referrer`. La página estática `web/cita.html`
también declara `<meta name="referrer" content="no-referrer">` para evitar que el
token de `?t=` se propague como Referer al cargar recursos del mismo origen.

**Limitación pendiente:** los tokens no tienen vencimiento ni revocación independiente
en la base actual; los enlaces antiguos siguen permitiendo consultar el resumen. La
política no-referrer no elimina el token de la URL ni de los registros de acceso.
Antes de comercializar, definir retención posterior a la cita, revocación/rotación y
minimización o saneamiento de URLs en logs. No se debe inventar un plazo de expiración
sin definir primero el comportamiento esperado para clientes y negocios.


## Redacción de tokens en logs de aplicación

El manejador global de agotamiento del pool MySQL no debe registrar literalmente
la ruta de una petición a `/cita/{token}`, porque el token es una credencial bearer.
La aplicación sustituye ahora ese segmento por `[TOKEN]` en el warning de PoolError.
La prueba `test_logs_de_pool_no_exponen_tokens_de_cita` comprueba que el secreto
no aparezca en el log.

Este control solo cubre ese mensaje explícito de la aplicación. Deben verificarse
por separado los access logs de Uvicorn, Render, proxies y cualquier sistema externo
de observabilidad. No asumir que la URL está saneada en esas capas.


## Validación de teléfonos recibidos

Los teléfonos enviados en reservas públicas, citas anotadas por el dueño y altas
de números bloqueados tienen una longitud máxima de 32 caracteres antes de la
normalización. Se mantiene compatibilidad con formatos comunes como `+52 228 123 4567`,
espacios, paréntesis y guiones. Las cadenas mayores se rechazan en validación de
entrada y no llegan a la consulta ni a la expresión regular de normalización.


## Índice para el límite de citas por cliente

El límite de citas próximas consulta por `negocio_id`, `cliente_telefono`,
`estado` y rango de fecha/hora. La consulta compara ahora la tupla
`(fecha, hora_inicio)` con la fecha/hora local actual para evitar envolver las
columnas en `TIMESTAMP()`. La migración 013 agrega un índice compuesto que
prioriza tenant, teléfono y estado antes del rango temporal.

La migración aún no se ha aplicado. Primero validar CI y el plan con `EXPLAIN`
en MySQL local; después el operador puede ejecutarla manualmente en Aiven.
No aplicar directamente en producción sin verificar.


Los candados de reservas usan `GET_LOCK`, que es global al servidor MySQL.
Su nombre se deriva mediante SHA-256 del esquema activo, el id del negocio y el
teléfono; el identificador final tiene 63 caracteres y no expone el teléfono.
Esto evita que negocios con IDs iguales en esquemas distintos se bloqueen entre
sí por accidente. El candado se libera explícitamente en el bloque `finally`.
