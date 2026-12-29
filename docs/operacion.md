# Operación de Agenda Ya · 29 de diciembre de 2026

## A09 · Disponibilidad y recuperación

Alexis Sanchez Portilla atiende los incidentes. El titular confirmó un cron con correo de fallo. Falta acreditar su destino, intervalo y una alerta de extremo a extremo. Configurar un monitor independiente contra `GET /salud` por HTTPS con validación TLS, sin redirecciones. Propuesta de intervalo de cinco minutos y aviso al primer fallo y recuperación. Exigir estado 200 y JSON de salud. La raíz no comprueba MySQL. No registrar cuerpos ni direcciones con credenciales.

- Probar desde fuera del proceso con `python -m scripts.monitor "$URL_SALUD"`. La salida distinta de cero requiere atención. Ensayar con un destino aislado que responda 503 y luego 200. Registrar recepción y recuperación sin provocar una caída real.
- Verificar por separado tras cada despliegue con `python -m scripts.monitor "$URL_SALUD" --revision "$SHA_COMPLETO"` desde el mismo commit. Compara la revisión informada por RENDER_GIT_COMMIT y las versiones del esquema requeridas y observadas al arrancar. Si falta una cabecera, investigar. Una ampliación compatible puede dar alerta sin detener la API. Verificar el estado actual con el CLI de esquema bajo autorización.
- Si la API no responde, consultar estado del proveedor, reinicios, pool y TLS. Si falla tras una entrega, detener cambios y conservar o recuperar la última revisión compatible. Revisar posibles escrituras antes de reintentar cobros o reservas. Escalar al proveedor si falla la infraestructura. Confirmar salud estable y conciliación antes de cerrar.
- Sigue pendiente contratar capacidad permanente, separar cuotas de Caja Rápida y medir disponibilidad real. El cron no sustituye capacidad reservada. No se activó ni modificó ningún proveedor.

## M22 · Evidencia y alertas

Según las pruebas comunicadas por el titular el 28 de diciembre de 2026, el buzón Zoho recibió y envió mensajes, y se observaron SPF, DKIM y DMARC aprobados. El titular confirmó la recuperación con Resend y correos de fallo del cron. Estas pruebas no sustituyen la verificación de cada remitente ni de los rebotes. Suplente pendiente de designación. No publicar la dirección operativa.

- Preparado para procesar en un entorno de confianza lotes incrementales de logs de cinco minutos con `python -m scripts.alertas < lote`. Solo emite categorías. Recoge saturación del pool, limpieza fallida repetida, respuestas 5xx, fallos de reserva, correo y volumen observado al abrir la agenda. Integrar también la salida del monitor. La señal de volumen del panel puede repetirse durante un día. Agrupar por incidente, evitar reenviar lotes y revisar el panel antes de actuar. No se anulan citas.
- La entrega requiere habilitar explícitamente `--enviar`, configurar ALERTAS_EMAIL con el buzón operativo acordado, RESEND_FROM y RESEND_API_KEY fuera del repo y proporcionar lotes sin solapamiento. No se activó ninguna tarea. Un error de entrega debe avisar por el cron independiente. Ante una respuesta incierta, verificar en el proveedor antes de repetir. Una aceptación HTTP no acredita recepción.
- Cada mes y después de cambios comprobar entrega entrante y saliente, autenticación por remitente, rebote controlado en el proveedor, certificado HTTPS y renovación de dominio a 30, 15 y 7 días del vencimiento. Registrar fecha UTC, categoría, resultado, responsable, recepción, acuse y resolución, sin mensajes originales, direcciones, citas, enlaces privados ni secretos. Faltan las comprobaciones externas de TLS, renovación, rebotes y alertas simuladas con recepción por el titular y suplente.

## B09 · Contactos

En `contactos.py` se distinguen ventas, soporte, privacidad y el contacto técnico público de push. El panel recibe el WhatsApp de ventas con el plan. La portada y el aviso conservan enlaces estáticos que funcionan sin API ni JavaScript. Para cambiar un canal, editar el directorio y ejecutar `python -m scripts.sincronizar_contactos --escribir`. Revisar el diff, verificar enlaces, número visible y correo con `python -m scripts.sincronizar_contactos` y ejecutar `python -m pytest tests/test_contactos.py`. El contacto de privacidad requiere aprobación independiente.

Validar también las variables en cada entorno con el comando sin `--escribir`. VAPID_SUBJECT admite un correo de contacto técnico, una URI mailto de ese correo o una URL HTTPS. Sustituir el ejemplo del generador antes de configurarlo. Mantener ALERTAS_EMAIL exclusivamente en el entorno privado del operador. La validación de formato no confirma que un buzón reciba mensajes.
