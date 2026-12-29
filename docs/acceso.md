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

El correo del dueño activo registrado en la base recibe un enlace por 15 minutos. Solo sirve el último, una vez. El cambio revoca las sesiones y las suscripciones push. Si se perdió el buzón, no cambiar el destino por una petición informal. Seguir el procedimiento manual de esta guía.

## Activar TOTP sin perder acceso

Configurar en el servidor una clave Fernet propia y estable en `ADMIN_TOTP_KEY`. Generarla una vez en un entorno privado con `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Guardar una copia protegida fuera de Render. Nunca incluirla en el frontend ni en Git. No reutilizar SECRET_KEY ni COTIZACION_SECRET.

1. Con la migración 022 aplicada y el frontend nuevo, entrar con la contraseña actual. Configurar la variable por sí sola no exige ningún código.
2. Abrir **Configurar segundo factor**, volver a introducir la contraseña y añadir la clave manualmente en el autenticador (TOTP de seis dígitos cada 30 segundos). Guardar los diez respaldos en un lugar independiente. Si se interrumpe el proceso, se conserva el acceso anterior.
3. Verificar un código y confirmar. Se invalidan todas las sesiones y los factores anteriores de esa cuenta. Esperar al siguiente código antes de entrar. Los cambios administrativos requieren una segunda verificación realizada en los últimos cinco minutos. Si caduca, iniciar sesión de nuevo y revisar el cambio antes de guardarlo.
4. Si se pierde el dispositivo, entrar con la contraseña y un respaldo, que se consume una sola vez. Si se pierde la variable, restaurarla desde la copia. Los respaldos funcionan sin ella. Para reemplazar el factor, configurar una clave de servidor válida y repetir el alta. Reemplazar la variable afecta a todos los administradores. No borrarla para intentar desactivar TOTP.

Los eventos del servidor incluyen operador, negocio cuando corresponde, ruta, resultado y correlación. No son un archivo inmutable. Enviar solo las categorías al buzón operativo privado. Revisar los registros técnicos de seguridad a los 90 días. Autorizar manualmente el retiro tras descartar incidentes y obligaciones pendientes. Verificar por separado la retención efectiva de cada proveedor.

## Límites y proxy

La 023 guarda ventanas compartidas por operación en MySQL. Las claves son HMAC, no IP ni correos en claro. Todas las instancias deben compartir base y SECRET_KEY. Rotar la clave reinicia las cuotas e invalida sesiones. Cada evaluación añade una escritura y una lectura, con limpieza periódica acotada. Solo las sondas / y /salud conservan la cuota local por proceso para poder diagnosticar cortes de MySQL. Mantener inicialmente un proceso y vigilar latencia, conexiones y errores de MySQL. La cuota de alta Google de 5 por día por IP es independiente del alta asistida autenticada en administración.

Validar en un entorno autorizado con la misma cadena de proxies. En acceso directo usar Uvicorn con `--no-proxy-headers`. Detrás de proxy, comprobar que sanea X-Forwarded-For y limitar FORWARDED_ALLOW_IPS a sus IP o redes verificadas. Nunca usar * ni confiar directamente en cabeceras del cliente. Desde dos redes de prueba comprobar que una cuota agotada en una no afecta a la otra y que variar una cabecera enviada por el cliente no cambia el resultado. Contar `rechazo_429` por plantilla de ruta y método. Evitar logs de acceso con IP o URL completa. Queda pendiente confirmar la topología real con el proveedor.

## Intentos de acceso

El login mantiene 10 intentos por minuto y red. Al tercer fallo de contraseña o segundo factor, la identidad espera 2 segundos. Cada nuevo fallo admitido duplica la espera hasta 60 segundos. Los rechazos durante la espera no la prolongan. El éxito o 15 minutos sin fallos la reinician. La misma respuesta y espera se aplican a direcciones desconocidas. Las alertas de administración se registran como `alerta_login_admin` con ID interno. Seguir [el procedimiento de alertas](operacion.md).

## Sesiones y CSP

El superadmin conserva el token solo en memoria del documento durante 30 minutos como máximo. Al recargar debe entrar de nuevo. Al entrar a la página se elimina el token persistente anterior y la API rechaza las credenciales administrativas antiguas. Salir revoca el JWT en el servidor. Recargar por sí solo no lo revoca. El dueño mantiene los 30 días actuales. La memoria sigue siendo accesible a código ejecutado en la página.

Se aplican restricciones de objetos, URL base y marcos en HTML estático y dinámico. La política ampliada de scripts, estilos, imágenes y conexiones está en modo informe. Revisar DevTools, sin colector remoto de URL privadas. En un preview la API sintética puede aparecer en los informes. Chromium local sustituye el origen y recoge infracciones en memoria, usando un botón de Google simulado. Probar Google real, imágenes, colores, QR y vista previa antes de endurecerla.

## Orden de despliegue del bloque 4

1. Antes de fusionar, comprobar el certificado HTTPS y las redirecciones de cada host, incluidas las dos webs y la API. Revisar si el proveedor ya emite HSTS, evitar duplicarlo o reducir una política más fuerte. En esta rama empieza en 300 segundos por host, sin preload ni subdominios. Aumentar el plazo solo después de verificar renovación y compatibilidad. Bootstrap e iconos usan integridad SHA-384 con CORS anónimo. Si se actualizan, verificar primero los archivos y actualizar los hashes en las plantillas y en CI. Google Identity y las fuentes dinámicas se prueban aparte.
2. Confirmar respaldo recuperable y esquema 020 con el CLI de esta rama. En la base correcta aplicar una sola vez, en orden, [021_recuperacion.sql](../db/migraciones/021_recuperacion.sql), [022_factor_admin.sql](../db/migraciones/022_factor_admin.sql) y [023_limites.sql](../db/migraciones/023_limites.sql). Después de cada paso ejecutar `python esquema.py --base "$DB_NAME" --esperada 021`, sustituyendo el número por el del paso. Detenerse ante discrepancias. Las nuevas tablas son necesarias para arrancar con el código nuevo.
3. Preparar Resend y los secretos en el backend. Son opcionales para arrancar. Para evitar un intervalo sin recuperación de dueños, verificar el envío en un entorno aislado antes de retirar el panel antiguo. Sin correo configurado, el dueño aún puede iniciar sesión por los medios que ya tenía.
4. Cuando se autorice la integración, promover la API y después la web. Si ambos despliegues son automáticos, esperar a que todas las instancias y ambas webs sirvan la versión nueva antes de activar TOTP. Comprobar salud, acceso con contraseña, recuperación de prueba y revocación. Recargar las pestañas antiguas.
5. Activar y probar TOTP según el procedimiento anterior. Entrar con un código nuevo y comprobar un respaldo en otra pestaña. Conservar los restantes y la copia de la clave por separado. Una vez inscrito un administrador, volver al backend anterior omitiría el segundo factor. Ante problemas aislar la administración y corregir hacia adelante, sin borrar tablas ni secretos.

## A06 · Recuperación manual de un dueño sin acceso al correo

1. Intentar primero la recuperación con el proveedor del buzón. Si falla, Alexis abre un expediente restringido con folio, negocio, fecha UTC, motivo y canal de origen. Informar al contacto anterior sin exponer datos de citas. Una conversación por WhatsApp, un recibo reenviado o un teléfono público por sí solos no bastan.
2. Comprobar dos evidencias independientes ya vinculadas al dueño. Por ejemplo, una sesión válida y una referencia de pago cotejada en la cuenta receptora. Verificar por separado el control del nuevo buzón. Si hay contradicciones o faltan pruebas, detener la solicitud, proteger la cuenta ante indicios de suplantación y resolver la controversia antes de modificarla.
3. Alexis registra la decisión y el tipo de evidencia, sin guardar contraseñas, códigos ni documentos completos. Solo con autorización documentada, usar un procedimiento de mantenimiento restringido y probado en aislamiento. Validar usuario, negocio y unicidad del correo. Desvincular el inicio anterior con Google, invalidar la contraseña anterior, enlaces de recuperación, sesiones y suscripciones push. No establecer una contraseña conocida por soporte. Tramitar el restablecimiento ordinario al nuevo buzón.
4. Comprobar rechazo del acceso anterior y acceso del titular. Avisar por ambos canales y documentar resultados y cierre. El trámite es manual y no habilita un cambio de correo en el superadmin.

## Emergencia del superadmin

Mantener fuera del servidor y en ubicaciones protegidas independientes el material de recuperación, los códigos de un solo uso y el acceso de emergencia a las cuentas de infraestructura. Comprobar su disponibilidad al rotar claves. No compartirlos con soporte.

Si también se pierden los respaldos, suspender las acciones administrativas y registrar el incidente. Recuperar la identidad del titular mediante los procedimientos oficiales de los proveedores y contrastar evidencias independientes de control de la infraestructura. Sin acreditación, mantener el bloqueo. Con aprobación documentada de Alexis, preparar en aislamiento la recuperación del administrador, invalidar sesiones y credenciales expuestas y registrar un factor nuevo antes de reabrir el acceso. Verificar un acceso normal y el rechazo de las credenciales anteriores. Conservar evidencias mínimas y revisar la actividad del periodo. No hay contraseña universal ni excepción al segundo factor en la aplicación.

La verificación por código del WhatsApp comercial y los recordatorios automáticos quedan aplazados hasta definir proveedor, consentimiento, costos y alcance. Continúan la doble captura y los recordatorios manuales.
