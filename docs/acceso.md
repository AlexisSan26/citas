# Acceso de dueños y administración

## Recuperar contraseña

En Resend, verificar un dominio propio de envío, preferiblemente un subdominio independiente. En Cloudflare DNS, copiar de la pantalla **Domains** el MX de retorno con su prioridad, el TXT de SPF del mismo nombre y el TXT DKIM. Usar los valores exactos de la región y el dominio elegidos. No activar recepción ni sustituir MX de correo existente. Evitar dos SPF en el mismo nombre. Revisar DMARC con el responsable del dominio. Deshabilitar rastreo de clics y aperturas en el dominio transaccional. Esperar el estado Verified y crear una clave limitada a enviar desde ese dominio.

Configurar solo en el backend, sin comillas ni valores en Git.

| Variable | Valor |
| --- | --- |
| RESEND_API_KEY | Clave de envío de Resend |
| RESEND_FROM | Remitente autorizado del dominio verificado |
| RECUPERACION_ORIGEN | https://agenda.sancodex.com en producción. En pruebas usar un origen HTTPS propio y aislado |

La API usa [POST /emails](https://resend.com/docs/api-reference/emails/send-email) por HTTPS. [DNS de Cloudflare](https://resend.com/docs/guides/dns/cloudflare). Si falta configuración, solo la solicitud de correo queda indisponible. La respuesta 202 evita revelar cuentas y no acredita la entrega. Vigilar errores del proveedor sin registrar enlaces, credenciales ni correos. Usar una cuenta controlada para comprobar la entrega y el enlace en móvil.

El correo del dueño activo registrado en la base recibe un enlace por 15 minutos. Solo sirve el último, una vez. El cambio revoca las sesiones y las suscripciones push. Si se perdió el buzón, no cambiar el destino por una petición informal. Queda para el bloque 9 definir responsable, evidencias independientes y autorización de la recuperación manual. Hasta entonces usar el proceso de recuperación del proveedor del buzón.
