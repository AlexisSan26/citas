# Base de datos de Agenda Ya

## Capacidad de conexiones

`DB_POOL_SIZE` reserva entre 1 y 32 conexiones por proceso. El valor predeterminado es 8. El conector abre el pool al arrancar, así que la capacidad debe incluir también los procesos nuevos mientras conviven con los de un despliegue anterior.

Calcular `DB_POOL_SIZE × workers por instancia × instancias simultáneas`. Sumar las conexiones de Caja Rápida si comparte el servidor, las de herramientas y tareas y un margen operativo. Comparar con la cuota real del servicio MySQL. Por ejemplo, 4 conexiones por proceso, 2 workers y hasta 3 instancias simultáneas reservan 24 conexiones para Agenda Ya. Contrastar con latencias, saturación del pool y respuestas 503 antes de ajustar ese valor.

## Consulta de próximas citas

El índice de la migración 013 ordena por `negocio_id, cliente_telefono, estado, fecha, hora_inicio`. La consulta usa igualdades en las primeras tres columnas y distingue fechas posteriores de horas posteriores dentro de la fecha actual. Una cita que empieza exactamente a la hora de corte queda fuera. Para verificar el plan en un entorno aislado, ejecutar `EXPLAIN FORMAT=JSON` con datos representativos y comparar `key`, `used_key_parts` y filas estimadas con la consulta anterior. El optimizador elige el plan según las estadísticas de cada instancia.

## Migración 014 de suscripciones push

- Confirmar MySQL 8 con InnoDB, migraciones 001 a 013, respaldo recuperable y `@@SESSION.foreign_key_checks = 1`.
- Ejecutar por separado la consulta inicial de 014. Debe devolver cero filas. Si hay suscripciones incompatibles, verificar su origen y resolverlas antes de instalar la clave. La migración no reasigna usuarios ni elimina datos.
- Programar una ventana con escrituras de suscripciones y cambios de usuario suspendidos. Asegurar capacidad de almacenamiento y tiempo para el DDL. MySQL puede reconstruir tablas o bloquear escrituras al validar la clave. Cada `ALTER TABLE` confirma por separado.
- Revisar `SHOW CREATE TABLE usuarios` y `SHOW CREATE TABLE push_suscripciones`. Confirmar el índice único padre, el índice hijo, ambas columnas de la clave foránea y `ON DELETE CASCADE`. Repetir la consulta de prevalidación.
- Si falla el segundo `ALTER`, comprobar si el índice único padre quedó aplicado. Después de corregir la causa, retomar desde el paso faltante. Para revertir una aplicación completa, quitar primero `fk_push_negocio_usuario` y después `idx_push_negocio_usuario` de `push_suscripciones`. Por último, quitar `uq_usuarios_negocio_id` de `usuarios`. Las claves de la migración 003 conservan su comportamiento.

## Respaldos y restauración

1. Verificar con el proveedor qué respaldos están disponibles, la retención y el instante más reciente recuperable. Registrar la evidencia y el responsable.
2. Para un respaldo lógico, usar `mysqldump --single-transaction --quick --hex-blob --no-tablespaces --set-gtid-purged=OFF` con TLS verificado y credenciales fuera del comando. Indicar el esquema como argumento posicional sin `--databases`, para poder restaurar bajo otro nombre. Evitar DDL durante la captura. Guardar el dump cifrado y con acceso restringido.
3. Restaurar en una instancia MySQL 8 aislada con un esquema vacío y una cuenta limitada a ese esquema. Comprobar el destino antes de importar. Mantener deshabilitados los envíos push y demás integraciones externas.
4. Comparar conteos por tabla y negocio, comprobar claves foráneas y validar que las imágenes BLOB se recuperan. Probar lectura de agenda y una reserva de prueba sobre la copia. Registrar fecha de corte, duración, errores y verificaciones. Eliminar la copia de prueba cuando termine el plazo acordado.
5. Medir el tiempo desde el inicio de la restauración hasta que la copia supera las verificaciones. Comparar ese tiempo con el RTO acordado y la antigüedad del punto recuperable con el RPO acordado. Registrar los objetivos junto con los resultados del ensayo.

## Verificación de la etapa 4

En MySQL 8.0.46 aislado se crearon tablas sintéticas con el índice y la clave compuesta definidos desde el inicio. En dicho conjunto, la consulta anterior usó tres columnas del índice y estimó 2503 filas. La nueva usó las cinco columnas con acceso de rango y estimó dos filas. Se comprobó que el límite excluye una cita que comienza justo a la hora de corte. El motor rechazó relaciones de otro negocio o de un usuario sin negocio, y borró una suscripción al eliminar a su usuario.

Se restauró un dump sintético en otro esquema y se recuperaron 5006 citas y un BLOB con los mismos bytes. En esta etapa se usaron DDL inicial y datos sintéticos para las comprobaciones del motor. Sigue pendiente la restauración controlada de un respaldo del proveedor.

## Verificación de la etapa 12

La [suite de integración](../tests/README.md#api-y-mysql) ejecutó 266 pruebas en MySQL 8.0.46 local con el esquema completo definido desde cero, incluida la clave compuesta de 014. La prueba de suscripciones comprueba el rechazo de un vínculo entre negocios y el borrado en cascada. Otras 266 pruebas pasaron al crear un segundo esquema a partir de las definiciones del primero. Ambas corridas usaron datos sintéticos. El historial de migraciones se valida por separado en el contenedor de CI. Estas pruebas históricas no acreditan el estado del entorno de producción.

## Instalación y actualización

Usar MySQL 8.4 con InnoDB y utf8mb4_unicode_ci. Preparar las variables de conexión del entorno antes de ejecutar el verificador. Usar una instancia aislada y credenciales limitadas a la base de destino. El [inventario generado](migraciones.md) se actualiza con `python -m db.inventario`.

- **Local y CI desde cero.** Crear primero una base vacía con `CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci`. Con un usuario de instalación limitado a esa base, configurar `DB_NAME` y pasar el nombre esperado por separado a `python -m db.instalar --base agenda_local` (sustituir agenda_local por el destino verificado). Aplica `db/fase1_citas.sql` y 001 a 030 en orden. Si falla, revisar el último DDL confirmado antes de actuar. Solo para un laboratorio local desechable, se puede cargar después `db/demo.sql`, sin cuentas de ejemplo. Ningún archivo selecciona otra base. Verificar el resultado con `python esquema.py --base "$DB_NAME"`. El fixture de pruebas es una alternativa para la suite, nunca una migración.
- **Desde 014.** Confirmar el respaldo y suspender escrituras. Validar `python esquema.py --base "$DB_NAME" --esperada 014`. En esa misma base seleccionada, comprobar `SELECT DATABASE()` y aplicar solo 015 (aceptación), 016 (revocación), 017 (invitación), 018 (nombres), 019 (historial de movimientos), 020 (intentos de reserva), 021 (recuperación), 022 (factor del administrador), 023 (límites compartidos), 024 (publicación), 025 (cobros), 026 (cupos), 027 (métricas), 028 (zona horaria), 029 (evidencia de cobro) y 030 (condiciones), en ese orden. Tras cada archivo, comprobar el número correspondiente con `--esperada`. Si ya está en 030, omitir el SQL. Una versión parcial o desconocida exige comparar la estructura antes de continuar. No repetir un ALTER que ya terminó.
- **Pruebas previas y producción.** Separar bases, usuarios, secretos y evidencias. Ensayar en una copia aislada antes de la intervención autorizada. Comprobar primero las consultas previas incluidas en cada archivo. Registrar fecha, entorno y resultado por paso. Verificar 030 antes de promover la API y después el frontend. La aplicación no ejecuta migraciones.

El verificador consulta metadatos sin leer filas de clientes. Conservar su salida JSON en la bitácora privada del entorno solo si termina correctamente. La fecha es la de verificación. Las huellas de los archivos identifican la referencia local y la de estructura compara el destino con una instalación limpia. No certifican el historial de ejecución ni una transformación de datos anterior. El CLI, el instalador y CI exigen coincidencia exacta de la versión indicada, incluidos cotejamientos, nombres de índices y objetos adicionales. Investigar la diferencia sin borrar objetos ni sustituir la referencia por la base en duda.

## Compatibilidad al arrancar

Fuera de desarrollo, la API lee metadatos una vez al arrancar. Si la huella difiere de 030, contrasta los requisitos de `db/estructura_030.json`. Esta referencia se obtuvo con `esquema.estructura(conexion)` sobre una instalación limpia verificada de MySQL 8.4. Al actualizar el mínimo, generar la referencia desde la instalación de CI y comprobar su huella contra la versión exacta, como hace `tests/test_esquema.py`.

- La API arranca con advertencia ante tablas e índices adicionales, índices no únicos o marcas de creación y actualización ausentes, ampliaciones de VARCHAR y columnas nuevas que no obliguen a modificar los INSERT. También admite una versión posterior si conserva los requisitos. Si la huella no está registrada, informa de versión desconocida. No deduce un número a partir de objetos adicionales.
- Se detiene ante tablas requeridas ausentes o con otro motor, columnas incompatibles, cambios en nulabilidad, valores predeterminados o generación y columnas nuevas obligatorias sin valor automático. Exige las claves únicas completas, las relaciones entre tablas y los CHECK de referencia. Cambiar solo sus nombres es compatible. El control no predice todos los efectos de nuevas restricciones sobre las escrituras. Revisarlas antes de integrar.
- El cotejamiento exacto se comprueba en CLI y CI. Al arrancar, en texto normal se admite otro cotejamiento de utf8mb4. En claves de texto como correo y slug se exige además que conserve la comparación sin distinción de mayúsculas y no marque sensibilidad a acentos. Por ejemplo, utf8mb4_0900_ai_ci genera advertencia y utf8mb4_bin bloquea esas claves. La sesión revocada requiere ascii_bin. Un cambio de juego de caracteres bloquea el arranque. Revisar diferencias de orden, equivalencia Unicode y espacios finales incluso entre cotejamientos admitidos.

## Si MySQL no responde

El pool se crea al importar `database.py`. Un fallo ahí o al leer metadatos en el inicio impide que Uvicorn acepte tráfico. Esa instancia no puede recuperarse sola ni responder en `/salud`. Si la caída ocurre después del arranque, `/salud` responde 503 mientras falle la consulta.

Propuesta operativa pendiente de configurar con el responsable del servicio. Mantener la instancia anterior hasta que la nueva supere `/salud`. Para fallos transitorios de conexión, reintentar el arranque completo desde el supervisor con espera progresiva y un máximo entre intentos, y alertar si persiste el corte. Así se vuelve a crear el pool y a comprobar el esquema al regresar MySQL. Ante fallos de credenciales, TLS o estructura, detener la promoción e investigar. No omitir la verificación ni repetir escrituras.

### 028 · Hora del negocio

Con respaldo y la base seleccionada, validar `python esquema.py --base "$DB_NAME" --esperada 027`. Aplicar una vez `db/migraciones/028_zona_horaria.sql` y comprobar `python esquema.py --base "$DB_NAME" --esperada 028` antes de integrar. Actualizar primero la API con sus dependencias y después la web. Recargar las pestañas antiguas antes de dar de alta o publicar.

Los negocios existentes reciben `America/Mexico_City`. La migración y el selector en Apariencia conservan fecha y hora de citas y bloqueos. Las altas eligen la zona IANA y la confirman antes de publicar. Si hay citas pendientes se pide confirmación al cambiar de zona. Revisar con el cliente las marcadas en la agenda y en el enlace privado. Las nuevas reservas y cambios omiten horas repetidas, inexistentes o que atraviesen la transición. Suscripciones y cobros siguen el calendario del centro. Mantener al día los datos de zonas del sistema y de Python (tzdata en Windows).

## A08 · Recuperación independiente

Objetivos internos de Agenda Ya de 24 h de pérdida máxima de datos (RPO) y 24 h para restablecer servicio (RTO). Pendiente de activar y medir fuera del laboratorio. El respaldo del proveedor no demuestra restauración de un solo negocio.

1. Asignar usuarios y permisos exclusivos por esquema. En origen solo lectura de las tablas de Agenda Ya y metadatos necesarios. En destino solo lectura e inserción en la base de recuperación. Sin permisos sobre Caja Rápida. Poner límites de conexiones por cuenta y medir ambas cargas antes de añadir procesos. La copia usa una conexión. Evitar cambios de estructura durante la instantánea.
2. En un equipo protegido, crear una sola vez la clave Fernet con `umask 077 && python -c 'from cryptography.fernet import Fernet as F; open("copia.aykey","xb").write(F.generate_key())'`. Custodiarla aparte del respaldo, con copia de recuperación y acceso restringido. Rotar conservando las claves de copias vigentes. Separar también las claves de aplicación y segundo factor. No ponerlas en Git, logs ni líneas de comandos.
3. Preparar el entorno del proceso con `RESPALDO_CLAVE_ARCHIVO` (ruta) y prefijos `ORIGEN_` o `DESTINO_` para NAME, HOST, PORT, USER, PASSWORD y SSL_CA (ruta). Usar TLS verificado. Para el programador externo, ejecutar desde la raíz, con el entorno activado y montaje privado independiente, cada 12 h una vez autorizado. Ejemplo de tarea sin activar
   ```sh
   python -m scripts.respaldo copiar "$ORIGEN_NAME" "$DIRECTORIO_SEGURO/agenda-$(date -u +%Y%m%dT%H%M%SZ).aybackup"
   ```
   Comprobar salida exitosa y copia legible en almacenamiento independiente. Alertar por cada fallo o si la última instantánea válida alcanza 18 h. Nunca reemplazar la última copia buena. R2 y el programador quedan pendientes. Los ficheros parciales no sirven para recuperar.
   Mientras se aplaza el almacenamiento externo, hacer copias manuales desde ahora en un entorno autorizado y aislado. Con la clave correspondiente, agrupar copias por clave en directorios separados. Ejecutar `python -m scripts.respaldo revisar local "$DIRECTORIO_SEGURO"` en el directorio activo cada vez que se haga una copia y como control independiente. Solo lee archivos locales. Detecta ausencias, registros alterados, truncamientos y antigüedad de 18 h o más. Enviar la salida al proceso de alertas. La revisión de archivos no sustituye el simulacro. El plazo previsto de las copias externas es de 30 días. Revisar las que lo alcancen, retenciones pendientes y disponibilidad de otra copia válida antes de autorizar manualmente cualquier retiro. No activar caducidad automática.
4. Aislar otra instancia sin API, correos ni push. Preparar con el mismo commit una base vacía llamada `recuperacion_agenda_ensayo` mediante el instalador habitual. Verificar nombres, TLS y aislamiento. Ejecutar `python -m scripts.respaldo restaurar "$DESTINO_NAME" "$COPIA"`. El programa exige el esquema exacto, autentica cada fila, orden y final, verifica contenido por tabla antes de confirmar y no ejecuta SQL de la copia. Conservar hora de inicio del incidente, duración completa hasta la validación, antigüedad y resultado sin filas privadas. Hacer un simulacro mensual y tras cambios de esquema.
5. Verificar en aislamiento el negocio afectado, sus relaciones, agenda, extras y logos, así como registros de bajas posteriores. Reaplicar restricciones y supresiones antes de permitir accesos. Para una recuperación parcial extraer solo ese negocio, conciliar diferencias e identificadores y solicitar aprobación antes de cualquier reinserción. No sustituir la base compartida. Una restauración de servicio requiere rotar credenciales, invalidar sesiones y enlaces obsoletos y verificar /salud antes de reabrir. El ensayo automático en `test_respaldo.py` usa dos esquemas de MySQL desechable, no prueba tiempos reales ni otra instancia.

## 029 · Evidencia de cobro

Desde 028, detener escrituras y verificar el destino con `python esquema.py --base "$DB_NAME" --esperada 028`. Para copiar y ensayar la restauración antes del cambio, usar los comandos anteriores de esta rama con `--esperada 028` en ambos. Preparar el destino aislado con el instalador de `ccd97be` (028). Confirmar la recuperación antes de continuar. Aplicar una sola vez `db/migraciones/029_evidencia_cobro.sql` antes de fusionar y validar con `--esperada 029`. No se convierten planes, recibos ni giros. Los cuatro datos opcionales de los recibos antiguos quedan en NULL. Los nuevos se exigen desde la API. Continuar con 030 antes de integrar.

## 030 · Historial de condiciones

Con el esquema 029 comprobado y las escrituras todavía suspendidas, ejecutar una vez `db/migraciones/030_condiciones.sql`. Comprobar `python esquema.py --base "$DB_NAME" --esperada 030`. La tabla nace vacía. Si ya se aplicó 029, no repetirla. Para respaldar o restaurar 029 usar `--esperada 029` y el instalador de `fafe966` para el destino aislado. Actualizar la API y luego la web. Recargar las páginas de alta, activación y administración. Los formularios anteriores carecen de la confirmación separada.
