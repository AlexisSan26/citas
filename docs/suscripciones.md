# Alta y suscripciones

## Actualizar desde 023

1. Confirmar respaldo recuperable y suspender escrituras y altas durante el cambio. Desde esta rama verificar el destino con `python esquema.py --base "$DB_NAME" --esperada 023`. Si no coincide, seguir la [guía de base de datos](base-de-datos.md). No repetir migraciones.
2. Revisar los negocios marcados como pagados. La conversión parte de que ninguno pagó. Si cambió ese dato, detenerse antes de 025. Anotar las fechas de prueba y los equipos de más de cinco personas para comprobarlos tras la actualización.
3. Antes de fusionar, aplicar en orden los cuatro archivos de `db/migraciones/`. Tras cada archivo ejecutar la misma comprobación con su número. La verificación estructural no sustituye la comprobación de datos.

| Archivo | Qué comprobar |
| --- | --- |
| `024_publicacion.sql` | Todos los negocios anteriores siguen publicados. Su fecha de publicación queda desconocida. |
| `025_cobros.sql` | Los antiguos pagados tienen cortesía hasta el 31 de enero de 2027 inclusive. Las pruebas conservan su fecha. No se generan recibos. |
| `026_cupos.sql` | Sin cobros se permiten cinco profesionales activos. No se desactiva a nadie. Los diez lugares de fundador están libres. |
| `027_metricas.sql` | Inicialmente no hay clics ni fechas de primera reserva pública. No se infiere el canal de las citas antiguas. |

4. Verificar `python esquema.py --base "$DB_NAME"`. Coordinar la actualización de la API y luego la web antes de reabrir escrituras. El código anterior desconoce las cortesías y el borrador. Recargar el superadmin para recibir el nuevo formato paginado. Comprobar salud, acceso, reservas y recibos con datos de prueba en un entorno aislado. Ante un fallo de DDL revisar el último paso confirmado y no ejecutar otra vez la conversión de 025. Volver a la versión anterior requiere conciliar los datos y restaurar el respaldo si procede.

## Operación y pruebas

- Registrarse con Google o aceptar la invitación. Ese día de México es el primero de 15 en Barbería. Comprobar que el enlace aún no recibe reservas. Ensayar una reserva sin guardarla, revisar precios, equipo, horarios y contacto y publicar. Una página anterior debe seguir disponible.
- En el superadmin buscar un negocio y abrir Suscripción. Verificar el pago por fuera, elegir nivel y meses, anotar una referencia única del proveedor y el importe total en MXN. Evitar datos personales en la referencia. Revisar periodo y fecha de cupo antes de confirmar. Si falta la respuesta, revisar los recibos antes de actuar. La misma referencia no debe extender dos veces. El recibo es un registro interno. La cortesía tiene fecha final, no sustituye pagos vigentes y no cuenta como cobro.
- Solo cuesta $179 para 1 profesional activo, Equipo $249 hasta 3 y Barbería $349 hasta 5. Las funciones son iguales. Más de cinco requiere contactar con ventas. Los meses se suman al último día vigente o empiezan hoy si ya venció. Un mes sin día equivalente termina en el último día disponible. Las mejoras se aplican al cobrar y las reducciones al inicio del periodo pagado. Primero ajustar el equipo si supera el cupo de destino. Cuando hay una reducción pendiente se rechazan altas incompatibles para evitar desactivaciones automáticas.
- Para asignar fundador, marcar la casilla en el primer pago de Solo. Los meses que empiezan antes del aniversario del primer pago cuestan $149, hasta doce mensualidades. Los demás cuestan $179. Un cambio de plan o más de 15 días vencido elimina el beneficio sin liberar el lugar. Los avisos del panel indican la siguiente mensualidad y permiten escribir al WhatsApp de ventas. Probar faltando 7, 3, 1 y 0 días y al día siguiente. Comprobar que aún se pueden consultar y cancelar citas.
- El directorio muestra 20 negocios por página. La última actividad corresponde a creación de citas, no a accesos. La fecha de alta procede del registro del negocio y el primer pago de sus cobros. La primera reserva pública se mide desde 027. El alta y la última actividad se muestran en la zona actual del negocio. Publicación y primera reserva conservan el día local registrado. Pagos, prueba, avisos de renovación y vigencias siguen en hora del centro de México. Los resultados por giro y clics son globales aunque se filtre el directorio. Los contadores suman pulsaciones recibidas, no personas únicas. Si se cierra el navegador o falla la red puede perderse un clic. No se guardan identificadores de visitantes ni se vincula un clic a un negocio.
