# Alta y suscripciones

## Actualizar desde 023

1. Confirmar respaldo recuperable y suspender escrituras y altas durante el cambio. Desde esta rama verificar el destino con `python esquema.py --base "$DB_NAME" --esperada 023`. Si no coincide, seguir la [guía de base de datos](base-de-datos.md). No repetir migraciones.
2. Revisar los negocios marcados como pagados. La conversión parte de que ninguno pagó. Si cambió ese dato, detenerse antes de 025. Anotar las fechas de prueba y los equipos de más de cinco personas para comprobarlos tras la actualización.
3. Antes de fusionar, aplicar en orden los siete archivos de `db/migraciones/`. Tras cada archivo ejecutar la misma comprobación con su número. La verificación estructural no sustituye la comprobación de datos.

| Archivo | Qué comprobar |
| --- | --- |
| `024_publicacion.sql` | Todos los negocios anteriores siguen publicados. Su fecha de publicación queda desconocida. |
| `025_cobros.sql` | Los antiguos pagados tienen cortesía hasta el 31 de enero de 2027 inclusive. Las pruebas conservan su fecha. No se generan recibos. |
| `026_cupos.sql` | Sin cobros se permiten cinco profesionales activos. No se desactiva a nadie. Los diez lugares de fundador están libres. |
| `027_metricas.sql` | Inicialmente no hay clics ni fechas de primera reserva pública. No se infiere el canal de las citas antiguas. |
| `028_zona_horaria.sql` | Comprobar la zona del negocio y conservar la hora de las citas. |
| `029_evidencia_cobro.sql` | Sin asignar métodos, folios ni autorizaciones a cobros antiguos. |
| `030_condiciones.sql` | El historial de condiciones nace vacío. |

4. Verificar `python esquema.py --base "$DB_NAME"`. Coordinar la actualización de la API y luego la web antes de reabrir escrituras. El código anterior desconoce las cortesías y el borrador. Recargar el superadmin para recibir el nuevo formato paginado. Comprobar salud, acceso, reservas y recibos con datos de prueba en un entorno aislado. Ante un fallo de DDL revisar el último paso confirmado y no ejecutar otra vez la conversión de 025. Volver a la versión anterior requiere conciliar los datos y restaurar el respaldo si procede.

## Operación y pruebas

- Registrarse con Google o aceptar la invitación. Ese día de México es el primero de 15 en Negocio. Comprobar que el enlace aún no recibe reservas. Ensayar una reserva sin guardarla, revisar precios, equipo, horarios y contacto y publicar. Una página anterior debe seguir disponible.
- En el superadmin buscar un negocio y abrir Suscripción. Verificar el pago por fuera, elegir nivel y meses, anotar una referencia única del proveedor y el importe total en MXN. Evitar datos personales en la referencia. Revisar periodo y fecha de cupo antes de confirmar. Si falta la respuesta, revisar los recibos antes de actuar. La misma referencia no debe extender dos veces. El recibo es un registro interno. La cortesía tiene fecha final, no sustituye pagos vigentes y no cuenta como cobro.
- Solo cuesta $199 para 1 profesional activo, Equipo $279 hasta 3 y Negocio $379 hasta 5. Las funciones son iguales. Más de cinco requiere contactar con ventas. Los meses se suman al último día vigente o empiezan hoy si ya venció. Un mes sin día equivalente termina en el último día disponible. Las mejoras se aplican al cobrar y las reducciones al inicio del periodo pagado. Primero ajustar el equipo si supera el cupo de destino. Cuando hay una reducción pendiente se rechazan altas incompatibles para evitar desactivaciones automáticas.
- Para asignar fundador, marcar la casilla en el primer pago de Solo. Los meses que empiezan antes del aniversario del primer pago cuestan $169, hasta doce mensualidades. Los demás cuestan $199. Un cambio de plan o más de 15 días vencido elimina el beneficio sin liberar el lugar. Los avisos del panel indican la siguiente mensualidad y permiten escribir al WhatsApp de ventas. Probar faltando 7, 3, 1 y 0 días y al día siguiente. Comprobar que aún se pueden consultar y cancelar citas.
- El directorio muestra 20 negocios por página. La última actividad corresponde a creación de citas, no a accesos. La fecha de alta procede del registro del negocio y el primer pago de sus cobros. La primera reserva pública se mide desde 027. El alta y la última actividad se muestran en la zona actual del negocio. Publicación y primera reserva conservan el día local registrado. Pagos, prueba, avisos de renovación y vigencias siguen en hora del centro de México. Los resultados por giro y clics son globales aunque se filtre el directorio. Los contadores suman pulsaciones recibidas, no personas únicas. Si se cierra el navegador o falla la red puede perderse un clic. No se guardan identificadores de visitantes ni se vincula un clic a un negocio.

## A07 · Oferta 2026-12-29

Partiendo de 028 con respaldo confirmado, verificar `python esquema.py --base "$DB_NAME" --esperada 028`, suspender escrituras, aplicar 029 y verificar con `--esperada 029`, luego aplicar 030 y verificar con `--esperada 030`. Actualizar API y web en ese orden. La clave `barberia` sigue representando el plan superior Negocio. El giro Barbería no cambia. Documentos en revisión hasta validar domicilio, roles, IVA y facturación.

El dueño debe confirmar por escrito, antes del pago, la oferta, el total, los meses, cupos, fecha de cambio y renovación manual. Conservar la evidencia con acceso restringido y vincularla por folio opaco. El operador coteja el ingreso por transferencia o Mercado Pago y la evidencia, selecciona método y captura folio y referencia sin datos personales. El recibo interno no es CFDI. La confirmación del operador no sustituye la evidencia del dueño. No atribuir aceptación de condiciones definitivas a la lectura del borrador. No solicitar datos de tarjetas. Registrar por separado resolución, referencia de devolución y conciliación de reembolsos sin reescribir recibos originales. Aplicar la propuesta de reembolsos y el preaviso de 30 días descritos en el borrador solo tras su revisión.

### Evidencia de condiciones y renovaciones

El aviso de privacidad y las condiciones tienen documentos y controles independientes. La versión de condiciones inicial termina en `-borrador`. Solo se registra su lectura al crear la cuenta o aceptar la invitación, con la hora UTC del servidor. No se recaban aceptaciones definitivas de borradores. No publicar como definitivos hasta resolver domicilio y revisión del responsable.

Para una versión aprobada conservar las páginas anteriores sin editarlas. Crear otro archivo en `web/cuenta/condiciones-VERSION.html` con identificador nuevo, actualizar CONDICIONES, los enlaces, la versión de ambos formularios y el texto de sus casillas para pedir aceptación expresa. Publicar el documento accesible antes de activar la versión aprobada. Probar los dos formularios y el panel. En una versión sin el sufijo de borrador se guarda la aceptación. Los dueños sin esa versión reciben la solicitud en el panel. No se recortan periodos pagados ni se impide consultar y cancelar citas. Se verifica la aceptación antes de registrar otro pago. Cada cobro requiere además su propia evidencia externa.

Para aumentos, registrar oferta, fecha de entrada en vigor, comunicación individual por correo o WhatsApp con 30 días naturales de anticipación y confirmación previa a la renovación. Respetar el precio fundador vigente y los periodos pagados. El aviso y la verificación de pago son manuales. Sin confirmación, no solicitar el pago ni renovar. No se activan Stripe ni cobros automáticos.
