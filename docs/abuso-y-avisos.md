# Reservas y avisos del bloque 5

## A14 · Volumen y Turnstile

La agenda del dueño avisa al cargar o actualizar si la barbería recibió cinco reservas públicas en cualquier intervalo de diez minutos durante las últimas 24 horas. El pico se calcula por negocio, incluso con distintos teléfonos, días de cita o profesionales. No cuenta reenvíos del mismo intento, rechazos ni altas del panel. Cada alta pública guarda una marca anónima que caduca en la tabla de la 023. Revisar latencia de lectura y ajustar `RESERVAS_UMBRAL` en el backend si los picos son legítimos. El aviso no cierra horarios ni cancela citas. Revisar la agenda y confirmar por un canal conocido antes de compartir enlaces o cancelar desde la acción habitual.

En Cloudflare crear un widget Turnstile administrado para el host público. Publicar primero el código sin claves. Después configurar en el backend `TURNSTILE_SITE_KEY` (pública) y `TURNSTILE_SECRET_KEY` (secreta). Solo se activa si están ambas. Por defecto valida el host citas.sancodex.com. Para una prueba aislada usar otro widget y definir `TURNSTILE_HOSTNAME` con el nombre exacto del host, sin esquema ni ruta.

La API verifica la respuesta en [Siteverify](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/) antes de abrir la transacción. Comprueba éxito, host y acción reservar. Con claves configuradas rechaza pruebas inválidas e interrupciones del proveedor. La consulta del comprobante no requiere desafío. Un reenvío autorizado por A11 conserva los datos e intento originales y obtiene una prueba nueva. No se envían teléfono ni datos de cita a Siteverify. La aplicación no calcula huellas de dispositivo. Revisar con el responsable del aviso de privacidad el uso del proveedor antes de activarlo.

## M08 · Confirmación de contacto

Durante el alta de Google y el alta asistida, capturar dos veces el WhatsApp comercial. También se pide repetirlo al cambiarlo en Apariencia. La coincidencia reduce errores de captura y no acredita titularidad. En una reserva sospechosa, verificar el destino por un canal independiente antes de mandar información de la cita. Si hay duda, no enviar el enlace ni cancelar de forma automática.

Para corregir una cita próxima, abrir Más y Corregir WhatsApp. Confirmar el número con el cliente. Guardar invalida el enlace anterior, genera otro y deja pendiente el recordatorio. Se debe volver a abrir cualquier borrador de WhatsApp. La aplicación no puede revocar mensajes o datos ya compartidos. Para el bloque 9 quedan la elección y el costo de un proveedor de verificación por código, los criterios de riesgo y el procedimiento ante pérdida del número.

## M11 · Estado de avisos

En Recordatorios, abrir WhatsApp no marca nada. La marca manual indica lo que reportó el operador, sin acuse del cliente. En Más → Cuenta, comprobar si el dispositivo está sincronizado antes de pulsar Probar en este dispositivo. Una aceptación del proveedor tampoco garantiza que el sistema operativo lo muestre. Comprobar el aviso en la pantalla del teléfono. Si falla el registro, revisar la conexión y pulsar Volver a sincronizar avisos. Los rechazos de prueba registran el negocio y estado, sin claves ni URL privadas.

Los avisos de citas mantienen el transporte actual. No hay cola persistente, reintentos de entrega ni automatización de WhatsApp. Para el bloque 9 quedan el presupuesto y proveedor si se ofrece automatización.

## M12 · Riesgo aceptado

Por decisión del responsable, la notificación de cita conserva día, hora, servicio y extras. Según los ajustes del dispositivo, alguien con acceso a la pantalla bloqueada podría ver el detalle. No se cambia el contenido ni el service worker. El anuncio se limita a barberías. Antes de ofrecerlo a otras actividades revisar la sensibilidad de los servicios y el aviso de privacidad.

## M07 · Errores y reintentos

Las consultas JSON de acceso, panel y reservas tienen 20 segundos para recibir y leer la respuesta. Un 401 en login indica credenciales incorrectas. Un 402 muestra el motivo del plan, un 429 indica el límite y un error de servidor se distingue de falta de conexión o demora. Si hay Retry-After se respeta en la página abierta para el mismo método y ruta, por cuenta en el login. No recargar para eludir la espera.

Reintentar el arranque vuelve a leer los datos. El cliente no repite por su cuenta cambios con resultado desconocido. Antes de volver a guardar uno, revisar el estado de la agenda. La recuperación de reservas públicas conserva A11. Solo tras un 404 de consultar-intento y dentro de la vigencia se permite reenviar la misma solicitud con el mismo intento, con una verificación nueva cuando corresponda.
