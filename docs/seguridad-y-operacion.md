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

1. Continuar la matriz de pruebas de acceso cruzado por negocio para todos los endpoints. Ya existen pruebas para reservas, cotizaciones, extras, imágenes y asignaciones; la cobertura endpoint por endpoint sigue abierta.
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
- GitHub Actions puede cargar migraciones en su contenedor MySQL desechable. La aplicación de migraciones en Aiven se gestiona fuera de CI.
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

SlowAPI comparte contadores en MySQL desde la migración 023. Ver [operación del acceso](acceso.md).

La autenticación consulta MySQL para comprobar usuario, negocio y `token_version` en cada petición autenticada. Esto permite revocación inmediata entre instancias, pero añade una lectura por petición. Los JWT de negocio duran 30 días y los de admin 2 días; antes de comercialización debe definirse política de renovación, sesiones por dispositivo y cierre remoto. El arranque requiere al menos 32 caracteres en `SECRET_KEY`, sin contar espacios exteriores. Las cotizaciones rechazan reutilizar esta clave. Verificar la configuración antes de desplegar. Rotar la clave JWT cierra todas las sesiones.


## Cabeceras HTTP y endurecimiento del navegador

La política de cabeceras del bloque 4 para archivos estáticos y Functions se documenta en [acceso](acceso.md).


## Rate limiting y protección contra abuso

El backend usa SlowAPI con un límite general de 300 solicitudes por minuto y límites más estrictos en rutas sensibles: inicio de sesión y Google (10/minuto), cambio de contraseña (5/minuto), alta de negocio (5/día), cotizaciones (30/minuto), consulta de disponibilidad (60/minuto), creación de citas (10/minuto y 20/día por IP y negocio), y operaciones de cita mediante token (10–60/minuto según la operación). Las rutas de imagen e icono tienen límites específicos.

La clave de limitación se obtiene de la IP que recibe ASGI mediante request.client; no se confía en CF-Connecting-IP porque el API se consume directamente en Render y ese encabezado sería falsificable si el servicio no está detrás de Cloudflare. Existe una prueba automatizada que verifica que el encabezado no altera la IP calculada.


## Revisión de claims JWT y permisos

La autorización toma el rol efectivo de la base de datos y comprueba en cada petición que el id_negocio del token coincide con el del usuario. Los claims rol e id_negocio no deben ser fuentes autónomas de autorización. Se añadieron pruebas que alteran un JWT válido firmado para intentar elevar un dueño a admin y para cambiarlo a otro negocio; ambas solicitudes deben rechazarse. La validación CI de esas pruebas se debe comprobar antes de integrar.


## Cabeceras de seguridad de la API

La API FastAPI agrega a las respuestas normales y de error: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY` y `Permissions-Policy: camera=(), microphone=(), geolocation=()`. Se añadieron pruebas para verificar que las cabeceras aparezcan tanto en una respuesta 200 como en un 404.

HSTS se inicia con cinco minutos por host. La CSP ampliada se prueba en modo informe.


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
token de enlaces anteriores con `?t=` se propague como Referer. Los enlaces nuevos
usan `#t=` para que el servidor web no reciba el token. Al abrir un enlace antiguo,
el navegador sustituye la consulta por el fragmento después de la primera petición.
El aviso al negocio omite el enlace. Los recordatorios dirigidos al cliente lo conservan.

El enlace privado permite consultar una cita activa hasta 24 horas después de su fin, siempre que el negocio esté activo. El vencimiento del plan permite ver y cancelar. El enlace no da acceso al panel. Quedan pendientes la rotación independiente y la revisión de retención y registros en infraestructura.

## Redacción de tokens en logs de aplicación

El manejador global de agotamiento del pool MySQL no debe registrar literalmente
la ruta de una petición a `/cita/{token}`, porque el token es una credencial bearer.
La aplicación sustituye ahora ese segmento por `[TOKEN]` en el warning de PoolError.
La prueba `test_logs_de_pool_no_exponen_tokens_de_cita` comprueba que el secreto
no aparezca en el log.

Además, se agregó un filtro al logger `uvicorn.access` para sustituir tokens
de 32 caracteres hexadecimales en rutas `/cita/{token}` y en el parámetro
`?t=`. La prueba `test_filtro_access_log_redacta_token_de_cita_y_query`
verifica ambos formatos. El run CI `51073451886` del commit `9fa5816`
terminó en success: instalación, validación JavaScript, carga del esquema y
pytest completados.

La cobertura sigue limitada a los logs explícitos de la aplicación y al logger
de acceso de Uvicorn. No demuestra saneamiento en logs internos de Render,
proxies, CDN o plataformas externas de observabilidad. No asumir que esas capas
omiten la URL completa; revisar su configuración antes de comercializar.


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

El usuario confirmó el 22-dic-2026 que la migración 013 ya fue aplicada
manualmente en Aiven. No volver a ejecutarla. CI carga las migraciones en una
base MySQL aislada y no se conecta a Aiven. Queda pendiente revisar el plan con
`EXPLAIN` en un entorno local/aislado para confirmar el aprovechamiento del
índice; no hacer cambios operativos en la base compartida.


Los candados de reservas usan `GET_LOCK`, que es global al servidor MySQL.
Su nombre se deriva mediante SHA-256 del esquema activo, el id del negocio y el
teléfono; el identificador final tiene 63 caracteres y no expone el teléfono.
Esto evita que negocios con IDs iguales en esquemas distintos se bloqueen entre
sí por accidente. El candado se libera explícitamente en el bloque `finally`.



## Revalidación de disponibilidad pública

`GET /publico/{slug}/horas_libres` reutiliza ahora la validación de paquetes
que se ejecuta al cotizar y reservar. Esto evita ofrecer disponibilidad para
un servicio padre que requiere seleccionar una variante y obliga a revalidar
prestador, servicio, asignación y extras del mismo negocio. Una cotización
firmada no congela el catálogo: si el precio o la duración cambian, la ruta
devuelve conflicto y exige una nueva cotización; si el servicio deja de estar
activo, ya no se muestra disponibilidad. Las pruebas cubren variante omitida,
servicio desactivado después de cotizar y extra de otro tenant.

El código está en el commit `c855ca6` y las pruebas agregadas en `c984361`.
El run CI `51074017701` corresponde al SHA anterior a las pruebas nuevas y no
debe tomarse como validación de estas. Esperar un run que incluya el commit
`c984361` o uno posterior antes de declarar aprobada esta iteración.



## Consistencia de variantes y aislamiento en disponibilidad del panel

La ruta `GET /panel/horas_libres` valida ahora las selecciones nuevas mediante
`_detalle_paquete`, igual que el flujo de cotización y reserva. No muestra horas
para el servicio padre cuando existen variantes activas; la interfaz presenta las
variantes y reconoce que un prestador asignado al padre puede atenderlas. Las
variantes de un padre inactivo se excluyen del selector.

Al consultar disponibilidad para reprogramar (`cita_id`), el backend comprueba
que la cita exista en el tenant autenticado y corresponda al prestador y servicio
solicitados. La duración se conserva desde el registro histórico, incluso si
posteriormente se agregaron variantes al catálogo.

Pruebas añadidas en `tests/test_panel_agendar.py`. Los runs
`51074399407`, `51074419705`, `51074440983` y `51074488664` terminaron en
success. El commit `3f76677` añade el filtro de variantes cuyo padre está
inactivo; el run `51074728166` seguía ejecutando pytest al registrar esta nota.



## Ciclo de vida de JWT y sesiones

Ficha vigente al 28 de diciembre de 2026. Fuentes en `auth.py`, `web/js/sesion.js` y [acceso](acceso.md).

| Cuenta | Duración máxima por token | Dónde se conserva |
| --- | --- | --- |
| Negocio | 30 días | localStorage del panel |
| Superadmin | 30 minutos | Memoria de la página. Recargar requiere volver a entrar. |

No hay renovación silenciosa. Con segundo factor activo, las escrituras del superadmin requieren una validación de hace como máximo 5 minutos. Pasado ese tiempo hay que volver a entrar. La API valida la firma, caducidad, versión, usuario, pertenencia al negocio y revocación de la sesión. Lee el rol efectivo en MySQL. La vigencia del plan conserva las excepciones de consulta y cancelación.

Al salir se retira la credencial local y se solicita `POST /yo/salir`, incluso con plan vencido. Una respuesta exitosa confirma que MySQL registró en `sesiones_revocadas` el identificador de esa sesión hasta su expiración. También quedan inutilizadas sus copias. Las demás sesiones siguen vigentes. El cliente acepta un 401 como credencial ya rechazada. Cerrar la pestaña o recargar la administración no confirma una revocación.

**Si aparece «No se pudo confirmar el cierre en el servidor»**, el dispositivo ya hizo la salida local. Una copia del token podría seguir activa. Revisar la conectividad y el estado de la API. Si hay riesgo de acceso ajeno, desde un equipo de confianza cambiar la contraseña o usar la recuperación habilitada para el dueño. Para administración, seguir el procedimiento de [acceso](acceso.md). No solicitar al usuario el JWT ni pegarlo en informes. Entrar y salir de nuevo revoca únicamente la sesión nueva.

Cambiar o recuperar la contraseña incrementa `token_version` y elimina las suscripciones push del usuario. El cambio autenticado comprueba la versión en la escritura. El negocio recibe un token nuevo para el dispositivo actual y el superadmin vuelve a entrar. La baja de avisos de una salida normal se intenta por separado y puede fallar. Si continúan llegando, retirar el permiso de notificaciones del sitio en el dispositivo.

**Archivo del 25 de diciembre de 2026** · La guía en [48be215](https://github.com/AlexisSan26/citas/blob/48be215/docs/seguridad-y-operacion.md) describía una vigencia administrativa y un cierre local obsoletos. Sustituida el 28 de diciembre de 2026.

**Pendientes técnicos** · Evaluar un listado de dispositivos con revocación remota selectiva y validar la baja de avisos en teléfonos físicos con conectividad intermitente.

## Rate limiting y abuso de API

Para medir los rechazos, filtrar los registros del logger `api` por `estado=429`
y contar por `metodo` y `ruta` durante el intervalo elegido. Dividir entre el
total de respuestas de la misma operación para conocer la proporción. Se usa la
plantilla de FastAPI incluso si SlowAPI rechaza antes del enrutamiento. Evitar
agrupar por IP, URL, token o nombre de negocio.

En acceso directo iniciar Uvicorn con `--no-proxy-headers`. Si existe un proxy,
confirmar las IP o redes de los saltos administrados y que el proxy sanee
`X-Forwarded-For`. Configurar solo esas direcciones con `--proxy-headers` y
`FORWARDED_ALLOW_IPS` separadas por comas. Evitar `*`. Probar desde dos
orígenes que las cuotas se separan y que un encabezado del cliente no las
altera. La suite simula ambas rutas de entrada. No se verificó la cadena real.

SlowAPI aplica un límite general de 300/minuto por IP y límites específicos:
login/Google 10/minuto; cambio de contraseña 5/minuto; registro Google
5/día; ficha pública 60/minuto; imágenes/iconos 120/minuto; cotizaciones
30/minuto; disponibilidad 60/minuto; reservas 10/minuto y 20/día por IP+slug;
consulta de cita 30/minuto; disponibilidad de reprogramación 60/minuto; y
cancelación/reprogramación 10/minuto.

La función de IP utiliza `get_remote_address(request)` y deliberadamente no
acepta `CF-Connecting-IP` mientras no exista una cadena de proxy confiable.
Los contadores se agrupan por operación, sin incluir tokens ni identificadores de la URL. La cuota diaria de reservas también distingue el slug del negocio en minúsculas.

Antes de escalar, revisar cuotas por negocio, saturación del pool, proxies y alertas por ruta.
Los límites por IP también pueden afectar usuarios legítimos detrás de NAT,
por lo que no se deben endurecer sin observar tráfico real.



## Superficie pública y validación de entradas

La ficha pública entrega nombre, WhatsApp, Instagram, dirección, apariencia,
catálogo/precios/duraciones, extras, prestadores activos, IDs de catálogo y días
de trabajo. No entrega email del dueño, hash de contraseña, teléfonos de clientes
ni datos privados de citas. Los datos de contacto son visibles por diseño para
facilitar reservas; el dueño debe conocerlo al publicar su página.

Los tokens de cita se validan como 32 caracteres hexadecimales minúsculos
(128 bits aleatorios). Los extras por cotización están limitados a 20; el token
de cotización a 8192 caracteres. El servidor valida tenant y recalcula precio,
duración y extras; el frontend no es autoridad de esos valores. Los modelos
Pydantic limitan campos de nombre, teléfono, hora, precios y duraciones.

Las imágenes se almacenan por tenant y tipo permitido. La URL se versiona con
un parámetro aleatorio al reemplazarla, lo que evita que el cache de un año
mantenga la imagen anterior bajo la misma URL. Mantener este versionado si se
cambia el mecanismo de almacenamiento.

La revisión estática no equivale a fuzzing o prueba de carga. La superficie
pública debe seguir cubierta por pruebas negativas de tenant y pruebas de
entradas malformadas.

## Infraestructura y health checks

La aplicación expone dos comprobaciones con alcances distintos:

- `GET /`: respuesta estática; confirma que el proceso HTTP atiende solicitudes, pero no valida MySQL.
- `GET /salud`: ejecuta `SELECT 1` mediante el pool y devuelve 503 si no puede comprobar la base. Es una comprobación de disponibilidad conjunta API + MySQL, no una prueba aislada de vida del proceso.

No cambiar el health-check path de Render sin revisar primero la configuración actual y el comportamiento deseado. Si se utiliza `/salud`, una indisponibilidad de Aiven hará que el check falle aunque el proceso FastAPI siga ejecutándose.

El pool MySQL admite entre 1 y 32 conexiones por proceso mediante `DB_POOL_SIZE`. Usa 8 por defecto, con timeout de conexión de 10 segundos y espera de hasta 8 segundos por una conexión libre. El máximo teórico de conexiones de la aplicación es:

`DB_POOL_SIZE × procesos por instancia × instancias simultáneas`

Antes de escalar, sumar conexiones de Agenda Ya, Caja Rápida, herramientas administrativas y cualquier otro consumidor de la instancia MySQL compartida; contrastar el total con el límite contratado. No aumentar workers o pool sin esa medición.

No se encontraron manifiestos de Render/Cloudflare versionados en el repositorio. Comando de inicio, workers, health check, variables, dominios, branch de producción y ajustes de Pages Functions deben auditarse desde los paneles respectivos. Esta revisión no accedió ni modificó dichos paneles.

Las Pages Functions esperan hasta 8 segundos por la API para crear metadatos sociales y manifiestos dinámicos. Si la API está dormida o no responde, entregan una respuesta genérica. Web Push es best-effort y no dispone de cola persistente; los recordatorios de WhatsApp al cliente requieren acción manual. No presentar estos canales como entrega garantizada o automatización completa.

El middleware devuelve un `X-Request-ID` nuevo en las respuestas que pasan por él. El logger `api` registra ese identificador, la plantilla de ruta, el estado HTTP y la duración en milisegundos. Para investigar un fallo, busca el identificador de la respuesta en el registro de aplicación. La línea de correlación omite la URL concreta, los parámetros, el cuerpo y las credenciales. Si la suscripción al log se configura por logger, habilita el nivel `INFO` para `api`.

La instrumentación de métricas agregadas, trazas distribuidas y alertas sigue pendiente. El propietario reportó que Render Free recibe un keep-alive externo cada 10 minutos. Esa configuración vive fuera del repositorio y su función es enviar tráfico periódico. Los recordatorios al cliente siguen en el flujo manual del panel.


## Entrega y apertura de notificaciones push

Las notificaciones se programan con `BackgroundTasks` de FastAPI después de completar la operación principal. Esto evita que un error push revierta una cita confirmada, pero las tareas no son durables: un reinicio del proceso puede perder un aviso pendiente. Los envíos se realizan secuencialmente con timeout de hasta 10 segundos por dispositivo; no existe cola ni reintento persistente. Tratar Web Push como canal informativo de mejor esfuerzo, nunca como confirmación o recordatorio garantizado.

El service worker enfoca una ventana del panel compatible con el destino o abre una nueva. La página pública de reservas queda fuera de este recorrido. Los destinos se validan por origen y ruta.

La agenda visible señala, dentro de la fecha y el filtro en pantalla, la próxima cita activa que empieza en 15 minutos o menos. Se calcula al consultar la agenda y en sus recargas automáticas. Este aviso es local al panel abierto y no programa mensajes para cuando esté cerrado.

Los recordatorios de WhatsApp muestran citas activas que aún no empiezan y cuentan con número de contacto. Abrir el mensaje deja intacto su estado. Una vez enviado, el dueño puede marcarlo manualmente. El panel envía la fecha y la hora que mostró y el servidor las compara bajo bloqueo antes de guardar. El estado registra una confirmación del dueño, no una confirmación de entrega de WhatsApp.

| Situación | Comprobación |
|---|---|
| Avisos del dueño ausentes | Revisar permiso del navegador, suscripción del dispositivo, vigencia del dueño y del negocio y configuración VAPID. Los avisos se originan después de guardar una reserva, cancelación o reprogramación pública. El proveedor push puede caducar una suscripción con 404 o 410. |
| El mensaje de WhatsApp carece del enlace de la cita | En desarrollo, revisar `URL_PUBLICA`. En producción el enlace usa `https://citas.sancodex.com`. |
| La marca de enviado devuelve `409` | Recargar Recordatorios y revisar el estado y horario actual de la cita. Reprogramar desde el panel o la página pública restablece la marca para el horario nuevo. |

Los recorridos automatizados simulan la entrega push y cubren la navegación del service worker. Sigue pendiente la prueba con permisos reales en Android, iOS y escritorio.


## Ciclo de vida de conexiones MySQL

El pool tiene 8 conexiones por proceso, resetea sesión al devolver conexiones y espera hasta 8 segundos por disponibilidad. No se reintentan automáticamente consultas ni transacciones que pierdan la conexión: el resultado puede ser incierto y repetir una escritura sin idempotencia podría duplicarla.

El health check `/salud` intenta cerrar cursor y devolver la conexión al pool de manera independiente. Un error al cerrar el cursor se registra y no impide intentar devolver la conexión. Esta protección se probó con un fallo simulado. No asumir que todos los `finally` de las rutas tienen la misma protección: queda revisar los cierres de recursos de forma sistemática, especialmente en operaciones transaccionales.

No aumentar pool/workers ni introducir reintentos automáticos sin medir la concurrencia, calcular conexiones totales y diseñar idempotencia. Las pruebas de desconexión y agotamiento deben ejecutarse en local o CI aislado, nunca contra la base Aiven compartida de producción.


## Limpieza defensiva de conexiones MySQL

Los endpoints de público, panel, administración, registro y autenticación utilizan
el helper `cerrar_recursos(cursor, conexion)`. El cierre del cursor y la devolución
de la conexión se intentan de forma independiente: una excepción de `cursor.close()`
ya no omite la llamada a `conexion.close()`. También se aplica a la lectura y limpieza
de suscripciones Web Push y al script de creación del superadmin. Los errores de limpieza se registran
sin sustituir la respuesta o excepción principal de la operación.

Las pruebas de regresión simulan ambos fallos de limpieza. Esto no sustituye una
prueba de estrés ni garantiza que el servidor MySQL acepte siempre el reset de sesión;
si la devolución al pool también falla, queda registrado y debe vigilarse como señal
de posible pérdida de capacidad del pool.


## Rollback defensivo

Las rutas transaccionales revisadas usan `revertir_transaccion`: si MySQL rechaza
el rollback, el fallo se registra y no sustituye la excepción original que la ruta
está procesando. Esto conserva la respuesta prevista y evita que el cleanup altere
el diagnóstico. El helper no reintenta operaciones ni asume que un commit cuyo
resultado se perdió haya sido revertido; esos casos requieren reconciliación del
estado antes de cualquier repetición.


## Comportamiento de mysql-connector-python 9.6.0 al devolver conexiones

La versión fijada por el proyecto es `mysql-connector-python==9.6.0`. En esta versión, `PooledMySQLConnection.close()` intenta restablecer la sesión y devuelve la conexión al pool desde un bloque `finally`. Si el reset lanza una excepción, el conector igualmente intenta devolverla a la cola. Al solicitarla de nuevo, el pool intenta reconectar si `is_connected()` indica que está desconectada; si el socket todavía aparece conectado, no repite el reset.

El ensayo M30 reprodujo la persistencia de una variable de sesión si el reset falla sin que el socket aparezca desconectado: no se puede asumir que toda sesión se haya limpiado correctamente. Mantener liberación explícita de bloqueos consultivos, evitar estado de sesión entre peticiones y registrar errores de limpieza. La API ejecuta reset_session explícitamente antes de devolver la conexión. Si falla se desconecta el canal para que el pool reconecte. Si también falla la desconexión se excluye esa conexión y se pide una nueva. Dos fallos seguidos generan un registro crítico fallos_consecutivos. Revisar el estado del servidor y la capacidad del pool antes de reiniciar. No repetir escrituras de resultado desconocido.

Un error durante `commit()` también puede dejar incierto el resultado: MySQL pudo confirmar aunque la aplicación perdiera la respuesta. No reintentar escrituras automáticamente. Antes se necesita idempotencia persistida o reconciliación del estado. No se han ejecutado pruebas de fallo real contra Aiven; las pruebas de reset, desconexión, deadlock y timeout deben limitarse a MySQL local/CI aislado.


## Deadlocks y lock wait timeouts

Los errores MySQL 1213 (deadlock) y 1205 (lock wait timeout) se clasifican como contención temporal en las operaciones transaccionales revisadas de público, panel, administración, registro y cambio de contraseña. La aplicación intenta rollback y responde HTTP 503 con `Retry-After: 2`. Otros errores mantienen su tratamiento habitual.

No se reintentan automáticamente reservas, cancelaciones, reprogramaciones ni escrituras de catálogo. El cliente puede decidir repetir la solicitud después de recibir el 503. Si la conexión falla durante `commit()`, el resultado puede ser incierto y no debe tratarse como un deadlock confirmado.

La clasificación cuenta con prueba unitaria y pruebas de integración que inducen ambos errores reales en el MySQL aislado de CI. También hay pruebas HTTP para subir y quitar imágenes del panel que verifican 503, `Retry-After: 2` y rollback ante 1213 durante commit. Las demás rutas se han revisado estáticamente, pero no se ha inducido el error de forma individual en cada endpoint. Nunca ejecutar estas pruebas contra Aiven compartido.


## Inventario histórico de CSP y HSTS anterior al bloque 4

En ese momento no había CSP ni HSTS configurados en `web/_headers`. Los recuentos históricos de 72/23/9 atributos inline quedaron superados: las cinco páginas HTML principales ya no contienen manejadores de evento, atributos `style` ni bloques `<script>` inline. Los listeners asignados desde JavaScript no equivalen a atributos inline.

Orígenes externos identificados: Google Fonts (`fonts.googleapis.com`, `fonts.gstatic.com`), jsDelivr (`cdn.jsdelivr.net`), Google Identity Services (`accounts.google.com`) y cdnjs (`cdnjs.cloudflare.com`). La API de producción utiliza `agenda-ya-api-epsh.onrender.com`. La futura `img-src` puede limitarse a `'self'`, `blob:` y el origen exacto de la API; logos/portadas ya validan host, protocolo y ruta permitida. No copiar automáticamente todos los hosts a todas las directivas: cada recurso debe asignarse a script/style/font/connect/frame/img/worker según su uso real.

Los bloqueadores actuales son la validación en navegador/preview de Google Identity Services, Coloris, QRCode.js, fuentes, carga de imágenes y PWA; la excepción temporal `style-src-attr 'unsafe-inline'` en rutas con Coloris/variables CSS; y la falta de un receptor/procedimiento de informes CSP con límites y retención definidos. HSTS requiere validar por separado el dominio de Pages y el host de API; la cabecera de Pages no protege el servicio de Render. No habilitar `includeSubDomains` ni `preload` sin comprobar todos los subdominios. No se ha cambiado configuración de producción.


### Extracción inicial de scripts inline

En la rama de auditoría, la portada y el panel ya no dependen de bloques JavaScript inline para configurar WhatsApp, aplicar el tema inicial, registrar el service worker o inicializar Google Identity Services. Estas tareas se trasladaron a archivos JavaScript del mismo origen. El atributo inline `onload` de Google también se retiró.

Este bloque describe el estado inmediatamente posterior a extraer los primeros scripts inline. Los handlers y estilos inline restantes se migraron en secciones posteriores; la ausencia actual está cubierta por pruebas estáticas. CSP continúa pendiente por validación de dependencias, estilos dinámicos y reportes, no por aquellos atributos ya retirados.


## Recuento ampliado de eventos inline y controles generados

Una segunda revisión estática detectó 71 atributos de evento entrecomillados en `web/panel.html`, 23 en `web/admin.html` y 9 en `web/cita.html`. El registro anterior indicaba 72 para el panel; existe una discrepancia de una ocurrencia que debe resolverse con un parser HTML antes de fijar una métrica definitiva.

También se localizaron atributos `on*` en plantillas dinámicas de cinco módulos: `admin.js` (4), `cita.js` (7), `agenda.js` (13), `agendar.js` (2) y `servicios.js` (7). El total de 33 es un mínimo de la muestra inspeccionada, no un inventario completo del frontend ni un recuento de controles únicos.

La migración segura se completó posteriormente mediante listeners delegados y atributos de datos, sin evaluar cadenas como código. Las pruebas actuales comprueban ausencia de atributos inline en las páginas principales. No se aplicó CSP ni se cambiaron cabeceras; los bloqueadores restantes están descritos en el estado vigente de esta sección.


## Migración inicial de eventos de la reserva pública

Se retiraron los 9 atributos de evento inline de `web/cita.html` y los 7 manejadores `onclick` que generaba `web/js/cita.js`. Las acciones estáticas y dinámicas ahora se resuelven mediante delegación explícita en `web/js/cita-eventos.js`; los identificadores y parámetros viajan en atributos `data-*`. No se ejecutan cadenas como código ni se usa `eval`/ `new Function`.

Se agregaron pruebas estáticas en `tests/test_frontend_security.py`. La CI más reciente de esta migración debe verificarse antes de marcarla como aprobada.

El inventario ampliado encontró más handlers generados en `admin-catalogo.js`, `admin.js`, `agenda.js`, `agendar.js`, `auth.js`, `bloqueos.js`, `horarios.js`, `prestadores.js`, `recordatorios.js`, `servicios.js` y `telefonos.js`. Se localizaron además asignaciones de propiedades `onload`, `onerror`, `onsubmit` y `oninput` que deben evaluarse separadamente. El escaneo estático de 29 módulos JavaScript no equivale a una validación dinámica exhaustiva.

No se ha activado CSP ni se han modificado cabeceras de seguridad.


## Delegación de eventos y preparación CSP

La rama de auditoría ya migró las acciones dinámicas de agenda, bloqueos, horarios, prestadores, recordatorios, servicios y teléfonos a listeners delegados. El despachador `web/js/panel-eventos.js` acepta claves explícitas `data-panel-action`/`data-panel-change`; no evalúa código ni nombres de función recibidos del DOM. Los mensajes de error usan claves de lista permitidas para reintentar.

La revisión estática de los ocho módulos anteriores no encontró atributos `onclick`, `onchange`, `oninput` u `onsubmit` restantes. La selección de día de la cita manual se conecta al listener de `agendar.js`. `apariencia.js` mantiene `img.onload`/`img.onerror` como propiedades asignadas desde JavaScript; no son manejadores inline de HTML.

Se añadieron pruebas de regresión en `tests/test_frontend_security.py`. La ejecución CI `51096403632` terminó con conclusión `success`: instalación de dependencias, sintaxis JavaScript y carga del esquema MySQL correctas; `pytest tests/ -q` reportó **190 passed, 2 warnings**.

Esto no habilita todavía una CSP estricta: quedan por resolver scripts/estilos inline, inventario de recursos externos y conexiones dinámicas. No se cambió ninguna cabecera ni configuración de Cloudflare/Render.


## Extracción de estilos inline

Los estilos inline de las páginas HTML auditadas se trasladaron a web/css/landing.css y web/css/privacidad.css. La portada ya no utiliza el atributo style para separar el encabezado de preguntas frecuentes; usa .preguntas-titulo. Se verificaron estáticamente las cinco páginas HTML principales: sin bloques style, atributos style, scripts inline ni atributos de evento HTML.

Se añadió una prueba para impedir regresiones; la CI `51096403632` la ejecutó dentro de la suite y terminó correctamente (**190 passed, 2 warnings**). No se habilitó CSP/HSTS ni se modificaron cabeceras de alojamiento. La política debe esperar al inventario completo de orígenes y a pruebas funcionales de todos los flujos.


## Segunda pasada de frontend y hosts externos

La revisión estática de los 29 módulos JavaScript de web/js no encontró atributos on* en plantillas ni asignaciones .onclick/.onchange/.oninput/.onsubmit. En apariencia.js permanecen img.onload e img.onerror como propiedades asignadas desde JavaScript. Los CSS revisados no contienen url() externas.

Los HTML cargan recursos de fonts.googleapis.com, fonts.gstatic.com, cdn.jsdelivr.net, accounts.google.com y cdnjs.cloudflare.com. La API se aloja en agenda-ya-api-epsh.onrender.com y las previsualizaciones locales usan blob:. Cada origen debe limitarse a la directiva CSP que realmente lo necesita. No se habilita CSP todavía: falta definir un mecanismo verificable para recibir/revisar reportes y probar los flujos completos. HSTS y cabeceras de alojamiento siguen sin cambios.


## Matriz CSP candidata (no desplegada)

La matriz CSP documentada en la sección 50 de `docs/auditoria-integral.md` distingue los orígenes por directiva. Los scripts locales y los recursos de Google Identity Services, jsDelivr y cdnjs se asignan a `script-src`; Google Fonts y jsDelivr a `style-src`; Google Fonts y jsDelivr a `font-src`; la API Render a `connect-src`; y el iframe local/GIS a `frame-src`. El service worker y el manifiesto son same-origin.

No se habilita todavía una política: las URLs de imágenes de negocio ya están restringidas en código al origen/rutas de la API y cubiertas por CI; Google GIS requiere validación en navegador y no existe un receptor CSP de reportes verificado. `style-src-attr 'unsafe-inline'` permanece como excepción temporal por Coloris y estilos dinámicos de apariencia. Se migraron los modales a clases CSS y se retiró un atributo style generado en el HTML de error de disponibilidad. No se modificó `web/_headers`, Cloudflare ni Render.


### CSP específica por ruta

La política debería evitar una excepción global de estilos: portada y privacidad pueden bloquear atributos inline; superadmin también puede hacerlo tras validar sus componentes; panel y cita pública mantienen una excepción temporal mientras dependan de Coloris y variables CSS dinámicas. Antes de codificar reglas por ruta en Cloudflare Pages se debe confirmar la resolución real de rutas limpias y Pages Functions.


## Cabeceras CSP: Pages Functions frente a assets

Cloudflare confirma que `web/_headers` solo afecta respuestas de assets estáticos y no respuestas generadas por Pages Functions. En Agenda Ya, `functions/[slug].js` y `functions/negocio/[[slug]].js` ya aplican `functions/_security-headers.js` a sus respuestas HTML. La CSP aún no está activa; cuando se apruebe, habrá que adjuntarla al helper y definir la política de assets estáticos en `_headers`. Fuente oficial: https://developers.cloudflare.com/pages/configuration/headers/.


## Verificación adicional de estilos inline

Los modales del panel y superadmin ahora usan la clase `.modal-fondo.abierto`, y el error de disponibilidad usa `.error-horas`; se retiró la escritura de estilos inline en esos flujos. Las pruebas también verifican ausencia de atributos `style` en plantillas JS y ausencia de scripts inline en las páginas HTML principales. CI `51098571965` terminó `success` con **192 passed, 2 warnings**, incluyendo validación de sintaxis JavaScript y esquema MySQL. Persisten variables CSS dinámicas y Coloris; no se ha activado CSP.


### Revisión de Functions HTML e imágenes de negocio

Las rutas `citas.sancodex.com/{slug}` y `agenda.sancodex.com/{slug}` son respuestas generadas/transformadas por Pages Functions. La documentación de Cloudflare confirma que `_headers` no se aplica a respuestas de Functions; las cabeceras de seguridad deben adjuntarse en el código que devuelve la respuesta. La rama ya contiene `functions/_security-headers.js`, helper compartido invocado por las dos Functions y limitado a respuestas `text/html`. Clona la respuesta preservando body, status, statusText y cabeceras funcionales. Añade nosniff, Referrer-Policy strict-origin-when-cross-origin, X-Frame-Options SAMEORIGIN y Permissions-Policy sin cámara/micrófono/geolocalización. No es necesario introducir un middleware global sin demostrar que aporta cobertura adicional.

La ruta de manifiesto dinámico devuelve JSON y no debe recibir una CSP pensada para documentos HTML. Los redirects deben conservar su `Location`. Antes de activar Report-Only hace falta un receptor de reportes propio y probado, con límites estrictos de tamaño/frecuencia, validación de esquema, retención mínima y redacción de URLs/datos. No se debe usar la BD transaccional Aiven para almacenar reportes crudos. El manifiesto JSON y los redirects no pasan por el helper. Se amplió CI para revisar sintaxis de los módulos de Pages Functions y se añadieron pruebas Node ejecutables: validación de URL frontend/Open Graph, preservación de status/body/cabeceras HTML y exclusión de JSON/redirects. CI `51103866516` terminó `success` (cuatro pruebas Node y `194 passed, 2 warnings` de pytest). No se ha desplegado ni probado en preview.

Los logos y portadas ordinarios se cargan mediante archivos validados y almacenados en MySQL; el backend genera una ruta relativa propia `/publico/{slug}/imagen/{tipo}?v=...`. `web/js/cita.js` y la Function de vista previa social ahora aceptan solo rutas de imagen `/publico/{slug}/imagen/logo|portada` bajo el origen y protocolo exactos de `API_URL`, validando con `URL` y rechazando credenciales, fragmentos, hosts externos y rutas ajenas. Open Graph usa el icono propio del sitio como fallback. La futura `img-src` puede limitarse a `'self'`, `blob:` (previsualización local) y el origen exacto de la API. No se inspeccionó la base de producción: si hay registros históricos externos introducidos manualmente, dejarán de mostrarse hasta migrarlos a la carga oficial. No se alteraron datos. La allowlist y el helper están cubiertos por CI, pero no se ha hecho prueba manual de navegador ni de preview.



### Subresource Integrity (SRI): inventario y estado

Las dependencias externas versionadas candidatas a SRI son Bootstrap CSS 5.3.0, Bootstrap Icons 1.11.3, Coloris CSS/UMD 0.25.0 y QRCode.js 1.0.0. Actualmente se cargan desde jsDelivr o cdnjs sin `integrity`/ `crossorigin`. No se deben inventar hashes: hay que calcular SHA-384 sobre los bytes exactos descargados de cada URL, verificar CORS y probar en preview antes de modificar HTML.

Google Identity Services se mantiene como integración administrada por Google, sin hash estático no documentado. Google Fonts usa CSS dinámico según navegador; SRI directo no resulta estable, por lo que podría evaluarse autoalojar las fuentes con revisión de licencias. No se cambió ninguna URL CDN ni se añadieron atributos SRI.


### Alta autónoma: aceptación del aviso de privacidad

El formulario envía `acepta_privacidad` como booleano. El servidor exige `true` antes de consultar a Google. El registro sigue sin guardar versión ni fecha de aceptación. Antes de abrir el alta al público queda publicar el aviso definitivo y definir qué evidencia conservar y durante cuánto tiempo. La validación del campo por sí sola no acredita la aceptación.


### Navegación desde notificaciones push
La baja de una suscripción exige coincidencia de endpoint, negocio y usuario propietario; otro usuario del mismo negocio no puede eliminar el dispositivo ajeno.


El service worker valida ahora el destino incluido en el payload antes de navegar: acepta únicamente el origen actual y las rutas `/negocio` o `/{slug}` del panel; ante un valor externo, esquema no permitido o ruta ajena, vuelve a `/negocio`. El parámetro query y el fragmento no se propagan. La prueba unitaria de esta normalización se ejecuta en CI mediante `tests/test_service_worker.mjs`; aún falta validar notificaciones reales en navegadores/dispositivos.


### Cierre de sesión y suscripciones push

El navegador intenta la baja local con `PushSubscription.unsubscribe()` aunque falte el JWT. Con la credencial intenta además borrar la fila remota. Tras esperar hasta 1,5 segundos por estas operaciones, el panel continúa con la revocación de la sesión. Ninguna de las bajas se garantiza si falla el dispositivo o la red. Consultar la ficha de sesiones de esta guía.

### Validación de longitud de contraseñas

Las contraseñas admiten un máximo de 72 bytes UTF-8 y no pueden contener el carácter nulo. Las nuevas requieren al menos 8 caracteres en la API y 10 en el script de superadmin. Una contraseña antigua de más de 72 bytes puede requerir restablecimiento. Los errores 422 omiten los valores de entrada y las respuestas privadas se sirven con `no-store`.


## Fallos temporales al verificar credenciales de Google

Los endpoints POST /auth/google y POST /auth/google/registro diferencian una credencial inválida (ValueError, HTTP 401) de errores de transporte/proveedor reconocidos por google-auth (GoogleAuthError, HTTP 503 y Retry-After: 5). El mensaje HTTP no incluye detalles internos. No hay reintentos automáticos ni creación de cuenta cuando el proveedor no pudo verificar la identidad. Las pruebas automatizadas cubren ambos endpoints simulando la indisponibilidad.


## Vinculación inicial de Google bajo concurrencia

La asociación de una cuenta existente con Google se realiza con un UPDATE condicional (google_sub IS NULL, usuario activo y rol dueño). Si otra solicitud gana la carrera, la solicitud actual solo continúa si el sub que verificó es el mismo que quedó asociado. La prueba concurrente garantiza que dos identidades distintas no puedan obtener ambas una sesión ni sobrescribir el vínculo.

## B08 · Pillow

Evaluación del 26 de diciembre de 2026. [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) incluye Pillow 13.0.0. Al revisar el aviso y el índice de paquetes no había una versión corregida publicada. El problema descrito depende de operaciones de división o módulo en ImageMath. Las rutas de Agenda Ya decodifican, normalizan y redimensionan imágenes sin usar ese módulo. No se identificó una ruta afectada en el código revisado. Esto no descarta otras vulnerabilidades.

La prueba B08 de `tests/test_imagenes.py` ejecuta logo y portada en PNG, JPEG y WebP, rechaza TIFF y lee los iconos de 192 y 512 px con ImageMath indisponible. Repetirla con cada cambio de Pillow o de procesamiento de imágenes. Revisar el aviso en la siguiente corrida semanal de CI y antes de integrar. Cuando haya corrección, modificar el pin de producción, regenerar ambos bloqueos y repetir ambas suites MySQL y navegador. La excepción aprobada para Pillow 13.0.0 y este aviso vence el 9 de enero de 2027 a las 00:00 UTC. Si pip-audit informa antes de una versión corregida, CI vuelve a bloquear la versión afectada. Al actualizar Pillow, retirar la entrada de `docs/excepciones-dependencias.json`.

### Recuperación de reservas públicas

Antes de enviar una reserva, la web guarda en `sessionStorage` la solicitud original, incluido el nombre, el teléfono, la cotización y un identificador aleatorio de 256 bits. La clave corresponde al negocio y la recuperación dura 30 minutos. Los datos se eliminan al confirmar, al recibir un rechazo definitivo o al detectar el vencimiento. Cerrar la pestaña o deshabilitar el almacenamiento puede impedir la recuperación tras recargar.

Ante un resultado incierto, la web consulta `POST /publico/{slug}/consultar-intento`. Si recibe el comprobante, lo muestra. Solo un 404 de esa consulta permite reenviar una vez la misma solicitud con el mismo `intento_id`. Si también se pierde el reenvío, el siguiente intento empieza por una nueva consulta. Sin conexión se conserva la solicitud para reintentar. Si la hora se ocupó o la cotización venció, se descarta el intento y se puede volver a elegir. El identificador es privado y debe ir en el cuerpo, fuera de URLs y registros.

La migración 020 guarda las huellas del intento, la solicitud y el enlace en la transacción de la cita. El acceso vence a los 30 minutos y se rechaza si se cambia el enlace o la cita deja de estar activa. El registro permanece hasta eliminar la cita para evitar reutilizar un intento vencido. Los clientes antiguos que omitan `intento_id` no tienen recuperación.

### M15 · Sondeo de paneles, diciembre de 2026

La agenda hace una lectura al abrir. Su primer refresco automático se distribuye entre 5 y 45 segundos. Después consulta cada 45 segundos solo si la agenda está visible, sin ventana abierta. Se mantienen los refrescos por aviso o al regresar.

Perfil local reproducible con `python -m pytest -s tests/carga_panel.py`, MySQL 8.4 desechable y TLS. Una ronda por panel con dos lecturas concurrentes de agenda y horas, ocho conexiones, una cuenta sintética y sin red externa. Para repetir el escenario inicial usar una dispersión de 10 segundos en vez de 40. La CPU y el pico de memoria corresponden al proceso Python que incluye el cliente de prueba, no al servidor MySQL. Los tiempos incluyen las dos lecturas.

| Paneles | Dispersión | p95 | Esperas de conexión | Máxima | CPU de un núcleo | Pico RSS |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 10 s | 186 ms | 0 | 0 ms | 10,8 % | 89 MiB |
| 100 | 10 s | 281 ms | 1 | 75 ms | 45,2 % | 90 MiB |
| 500 | 10 s | 13 795 ms | 1186 | 2769 ms | 123,9 % | 141 MiB |
| 500 | 40 s | 246 ms | 7 | 172 ms | 45,6 % | 92 MiB |

Cero respuestas fallidas en esas rondas. El ensayo no mide arranques simultáneos ni la capacidad en producción. Antes de añadir procesos medir el consumo de Caja Rápida y reservar margen operativo. Limitar las conexiones de cada usuario MySQL con el presupuesto real del servidor y mantener procesos por tamaño de pool dentro de ese presupuesto. Pendiente de infraestructura con el responsable en el bloque 9.
