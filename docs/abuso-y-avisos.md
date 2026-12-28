# Reservas y avisos del bloque 5

## A14 · Volumen y Turnstile

La agenda del dueño avisa al cargar o actualizar si la barbería recibió cinco reservas públicas en cualquier intervalo de diez minutos durante las últimas 24 horas. El pico se calcula por negocio, incluso con distintos teléfonos, días de cita o profesionales. No cuenta reenvíos del mismo intento, rechazos ni altas del panel. Cada alta pública guarda una marca anónima que caduca en la tabla de la 023. Revisar latencia de lectura y ajustar `RESERVAS_UMBRAL` en el backend si los picos son legítimos. El aviso no cierra horarios ni cancela citas. Revisar la agenda y confirmar por un canal conocido antes de compartir enlaces o cancelar desde la acción habitual.

En Cloudflare crear un widget Turnstile administrado para el host público. Publicar primero el código sin claves. Después configurar en el backend `TURNSTILE_SITE_KEY` (pública) y `TURNSTILE_SECRET_KEY` (secreta). Solo se activa si están ambas. Por defecto valida el host citas.sancodex.com. Para una prueba aislada usar otro widget y definir `TURNSTILE_HOSTNAME` con el nombre exacto del host, sin esquema ni ruta.

La API verifica la respuesta en [Siteverify](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/) antes de abrir la transacción. Comprueba éxito, host y acción reservar. Con claves configuradas rechaza pruebas inválidas e interrupciones del proveedor. La consulta del comprobante no requiere desafío. Un reenvío autorizado por A11 conserva los datos e intento originales y obtiene una prueba nueva. No se envían teléfono ni datos de cita a Siteverify. La aplicación no calcula huellas de dispositivo. Revisar con el responsable del aviso de privacidad el uso del proveedor antes de activarlo.
