# Auditoría integral de Agenda Ya

**Fecha de inspección:** 22 de diciembre de 2026  
**Rama base inspeccionada:** `main`  
**Commit base:** `44932bb23d411bddb5ea554663d46f35aaf84beb`  
**Rama de evolución:** `evolucion-profesional-agenda-ya`  
**Estado:** auditoría estática inicial; no equivale a certificación de seguridad ni a pruebas de producción.

## Seguimiento de la rama de evolución

Los apartados numerados conservan los hallazgos en el contexto de su inspección. Este cuadro registra el estado posterior a las etapas 3 a 12.

| Área | Evidencia en la rama | Documentación vigente |
|---|---|---|
| Seguridad | `674935f` refuerza sesiones, permisos y protección de credenciales. El alta exige el booleano de aceptación en servidor. | [Seguridad y operación](seguridad-y-operacion.md) |
| MySQL | `ff8830f` añade la migración 014, hace configurable el pool y mejora la consulta de próximas citas. | [Base de datos y comprobaciones](base-de-datos.md) |
| Backend | `d4fb0be` extrae reglas compartidas de los routers y agrega correlación por petición. | [Componentes y API](arquitectura-actual.md#topología) y [registros](seguridad-y-operacion.md#infraestructura-y-health-checks) |
| Reservas y catálogo | `0c34a51` alinea disponibilidad y confirmación. `1fc0dbd` integra variantes y extras en la cita manual. | [Operación de reservas](arquitectura-actual.md#operación-de-reservas) |
| Panel, página pública y móvil | `9c8900b`, `1063df4` y `fbe40ce` actualizan agenda, flujo de reserva y navegación táctil. | [Operación de reservas](arquitectura-actual.md#operación-de-reservas) y [recorrido de navegador](../tests/README.md#navegador) |
| Avisos | `920156b` distingue la confirmación manual de WhatsApp, mejora el aviso de agenda y ajusta la apertura del panel desde push. | [Entrega y apertura de notificaciones](seguridad-y-operacion.md#entrega-y-apertura-de-notificaciones-push) |
| Pruebas integrales | `321acae` registra 266 pruebas Python por corrida, 33 de JavaScript y dos recorridos de Chromium con API simulada. | [Guía de pruebas](../tests/README.md) |

Siguen abiertos la verificación de configuración y cuotas de los proveedores, el estado de 014 en Aiven, la restauración aislada de un respaldo real y las pruebas push en dispositivos físicos. El alta autónoma todavía requiere publicar el aviso definitivo y definir la evidencia de aceptación que se conservará. También queda validar CSP y HSTS en los dominios y rutas correspondientes, y medir el sistema bajo carga representativa.

## 1. Inventario comprobado

El árbol Git recursivo de la rama `evolucion-profesional-agenda-ya` devolvió **94 archivos** sin truncamiento: 91 archivos de texto y 3 iconos PNG.

| Tipo | Cantidad |
|---|---:|
| Python | 31 |
| JavaScript | 28 |
| HTML | 5 |
| SQL | 14 |
| CSS | 2 |
| Markdown | 5 |
| TXT | 2 |
| YAML | 1 |
| Webmanifest | 1 |
| Gitignore | 1 |
| PNG | 3 |
| **Total** | **94** |

El repositorio incluye backend FastAPI, frontend estático, dos Cloudflare Pages Functions, esquema inicial y 13 migraciones, 14 módulos de pruebas automatizadas, documentación y scripts operativos, y un workflow de GitHub Actions.

## 2. Arquitectura observada

- **Frontend:** HTML, CSS y JavaScript nativo, Bootstrap 5.3, Bootstrap Icons, Coloris y QRCode. No hay bundler ni framework SPA.
- **Backend:** FastAPI, Pydantic 2, mysql-connector-python, PyJWT, Passlib/Bcrypt, SlowAPI, Google Auth y pywebpush.
- **Datos:** MySQL 8/InnoDB. El esquema principal está en `db/fase1_citas.sql`; las evoluciones están en `db/migraciones/`.
- **Hosting:** frontend estático y Pages Functions en Cloudflare Pages; API FastAPI en Render; MySQL en Aiven.
- **Pruebas:** pytest + TestClient + MySQL 8 en GitHub Actions.

### Mapa de componentes

| Componente | Responsabilidad |
|---|---|
| `main.py` | Construcción FastAPI, CORS, compresión, rate limiting y registro de routers |
| `auth.py` | Login, JWT, validación de usuario, Google Login y cambio de contraseña |
| `database.py` | Configuración y pool MySQL |
| `models.py` | Contratos Pydantic y validación |
| `disponibilidad.py` | Cálculo de horarios libres y conflictos |
| `routers/publico.py` | Página pública, reserva, consulta, cancelación y reprogramación por token |
| `routers/panel.py` | Agenda y operaciones del propietario |
| `routers/admin.py` | Administración global de negocios |
| `routers/registro.py` | Alta autoservicio con Google y periodo de prueba |
| `push.py` | Envío Web Push |
| `helpers.py` | Comprobación de roles |
| `web/js/` | Lógica del panel, autenticación, catálogo, agenda, página pública y notificaciones |
| `functions/` | Rutas cortas públicas, panel por negocio, metadatos sociales y manifest dinámico |

## 3. Flujos funcionales reconstruidos

### Autenticación
1. El frontend envía correo/contraseña a `POST /login`, o credencial Google a `POST /auth/google`.
2. El backend valida la identidad y emite JWT firmado con HS256.
3. Las peticiones privadas envían el JWT como Bearer.
4. `get_current_user` verifica firma/expiración y contrasta usuario, negocio, rol y `token_version` con MySQL.
5. Los roles efectivos proceden de la base de datos.

### Alta de negocio
- El superadmin puede crear negocio y dueño desde `/admin/negocios`.
- El registro autoservicio valida Google y crea negocio, dueño, prestador inicial, servicios iniciales y horarios en una transacción.
- El periodo inicial se calcula a 15 días.

### Reserva pública
1. El cliente consulta `GET /publico/{slug}`.
2. Selecciona servicio, prestador, fecha y hora.
3. `GET /publico/{slug}/horas_libres` calcula disponibilidad en el servidor.
4. `POST /publico/{slug}/agendar` vuelve a validar negocio, teléfono, servicio, prestador, límite de reservas y disponibilidad.
5. La operación abre transacción READ COMMITTED y bloquea la fila del prestador con `FOR UPDATE`.
6. Inserta la cita, conserva el precio y emite token aleatorio de 32 caracteres hexadecimales.
7. Tras el commit, intenta enviar aviso push al propietario.

### Cancelación y reprogramación
- El cliente opera mediante token de cita.
- El propietario opera mediante endpoints autenticados y filtrados por negocio.
- La reprogramación pública sigue el orden de bloqueo prestador → cita.
- La duración y precio guardados en la cita permiten conservar condiciones históricas al editar posteriormente el catálogo.

### Notificaciones
- Web Push notifica nuevas citas, cancelaciones y reprogramaciones al propietario.
- El recordatorio al cliente abre WhatsApp con un texto preparado; el envío depende de una acción manual.
- No existe evidencia de envío automático de WhatsApp.

## 4. Modelo de datos observado

Tablas del esquema y migraciones:

- `negocios`: tenant, slug, apariencia, estado, vencimiento y plan.
- `usuarios`: identidad, hash de contraseña, rol, token_version y Google subject.
- `prestadores`: equipo por negocio.
- `servicios`: catálogo, servicios principales y variantes jerárquicas.
- `servicio_extras`: extras configurables por servicio principal.
- `cita_extras`: snapshot histórico de nombre, precio y duración de cada extra contratado.
- `prestador_servicios`: relación entre profesionales y servicios/variantes.
- `horarios`: turnos semanales.
- `bloqueos`: intervalos excepcionales.
- `citas`: reserva, estado, token, horario, precio histórico y marca de recordatorio.
- `imagenes`: logo/portada en BLOB.
- `push_suscripciones`: suscripciones de dispositivos.
- `telefonos_bloqueados`: bloqueo de números por negocio.

Las relaciones históricas entre citas, negocio, prestador y servicio cuentan con claves foráneas compuestas (migración 008). La relación `prestador_servicios` también tiene integridad multi-tenant reforzada mediante claves foráneas compuestas en la migración 011. Las nuevas relaciones multi-tenant deben conservar el mismo patrón.

## 5. Controles ya existentes

- Consultas SQL parametrizadas en los flujos inspeccionados.
- Contraseñas con Bcrypt y longitud máxima compatible con Bcrypt.
- JWT firmado, expiración y versión de token.
- Google ID token verificado en servidor.
- Roles admin/dueno/prestador.
- Filtros tenant en endpoints del panel.
- Validación de IDs de servicios/prestadores al asignarlos.
- Transacciones y bloqueo del prestador en reserva.
- Índice UNIQUE para impedir misma hora de inicio activa.
- Validación de contenido MIME por firma para imágenes; SVG rechazado.
- Validación de URL de endpoints Web Push.
- CORS por lista de orígenes configurada.
- Rate limiting para operaciones sensibles.
- Pruebas existentes de aislamiento, concurrencia, auth, catálogo, imágenes y push.

## 6. Riesgos y oportunidades priorizados

| Prioridad | Hallazgo | Consecuencia / trabajo requerido |
|---|---|---|
| Alta | Rate limiting en memoria | Los contadores se reinician y no se comparten entre procesos/instancias. Definir estrategia distribuida solo cuando la topología lo requiera. |
| Media | Integridad tenant en relaciones fuera de citas | La migración 008 ya garantiza en MySQL que las citas coincidan con el negocio de su prestador y servicio. Revisar relaciones de asignación y futuras tablas multi-tenant.
| Alta | Pruebas de concurrencia limitadas a intercalados específicos de CI | CI cubre conflictos seleccionados entre reserva, cancelación, reprogramación, horario, prestadores y catálogo; faltan estrés, deadlocks inducidos, fallos de conexión y varias instancias.
| Baja | Imágenes BLOB en MySQL | Las subidas ya se decodifican, limitan y re-encodean con Pillow; medir crecimiento y costo antes de evaluar object storage.
| Media | Pool de conexiones fijo por proceso | Documentar cálculo de conexiones totales según workers y límite de Aiven. |
| Media | Dependencia del backend en helpers privados de otro router | Extraer lógica de dominio compartida a un módulo neutral, sin refactor masivo. |
| Media | Zona horaria fija UTC-6 | Hacer explícita la zona horaria del negocio antes de vender fuera de una sola zona. |
| Media | Cabeceras HTTP limitadas | Diseñar CSP/HSTS y otras cabeceras según dominios, Google Identity, fuentes y Pages Functions. |
| Media | JWT de larga duración | Revisar duración, renovación y estrategia de revocación para sesiones de negocio y admin. |
| Media | Recordatorios no automáticos | Mantener la comunicación comercial precisa; automatizar solo tras definir proveedor, consentimiento y costo. |
| Media | Imágenes BLOB en MySQL | Evaluar costo/crecimiento frente a object storage; no migrar sin medición. |
| Media | README indica restauración no probada | Probar recuperación y documentar RPO/RTO antes de producción comercial. |
| Baja | `db/fase1_citas.sql` incluye datos demo | Separar esquema limpio y seed de desarrollo antes de estandarizar onboarding de desarrolladores. |
| Baja | Código frontend usa funciones globales y HTML dinámico | Mejorar consistencia y accesibilidad gradualmente sin introducir build tool por moda. |

## 7. Cambios iniciales realizados en esta rama

Commit `aed218e7099e0e0b56a90e2683e517207ddac095`:

- Se eliminó la caché de autenticación local. La versión del token y el estado del usuario/negocio se contrastan con MySQL en cada petición autenticada; esto permite revocación inmediata también con varias instancias.
- Se eliminó la dependencia `cachetools` y el mecanismo de invalidación de caché asociado.
- `GET /salud` ahora comprueba conectividad con `SELECT 1`, no revela el número de negocios y devuelve 503 si la base no está disponible.

**Impacto a vigilar:** validar el costo de una lectura SQL adicional por petición autenticada mediante pruebas de carga antes de aumentar workers. No se ha conectado ni modificado Aiven.

## 8. Límites de verificación

- El árbol de 94 archivos se obtuvo directamente de GitHub y no estaba truncado.
- La auditoría estática se basa en el código versionado; no se inspeccionaron secretos ni configuración privada de Render, Cloudflare o Aiven.
- No se ejecutó pytest localmente en esta sesión: no hay conexión al MySQL de pruebas del usuario ni se debe utilizar producción.
- No se ha probado carga real, restauración de respaldos, accesibilidad con lectores de pantalla ni comportamiento en dispositivos físicos.
- La validación local no sustituye CI. Para los cambios más recientes, GitHub Actions debe verificarse por SHA; el run `51048932949` del commit `a7061465306edace83b147587c1b4350524cc4dc` terminó con éxito, incluidos carga de esquema MySQL y `pytest tests/ -q`.

## 9. Segunda iteración: integridad multi-tenant y carga de imágenes

Commit `6a8528b`:
- Las imágenes subidas se decodifican con Pillow, se limitan a 4096 px por lado y 16 MP, se rechazan archivos animados y se vuelven a codificar sin metadatos.
- Las pruebas usan PNG real y verifican rechazo de contenido falso y dimensiones excesivas.

Migración `008_integridad_multi_tenant_citas.sql`:
- Agrega claves únicas compuestas a prestadores y servicios.
- Agrega claves foráneas compuestas desde citas para evitar que una cita mezcle negocio A con prestador o servicio de negocio B.
- Incluye consultas de prevalidación. El usuario confirmó que aplicó esta migración manualmente en Aiven.


## Evolución: variantes, extras y cotizaciones

En la rama `evolucion-profesional-agenda-ya` se añadió la migración 009:
`servicios.padre_id` permite variantes sin cambiar la referencia histórica
`citas.servicio_id`; `servicio_extras` guarda extras por servicio principal y
`cita_extras` conserva nombre, precio y minutos contratados como snapshot. El backend
calcula precio y duración, firma cotizaciones HMAC-SHA256 de hasta 30 minutos y vuelve
a validar los importes en la transacción de reserva. El panel ya dispone de operaciones
para administrar variantes y extras, y el flujo público permite seleccionarlos.

**Verificación de producción comunicada por el usuario (22-dic-2026):** las migraciones 008 y 009 fueron aplicadas manualmente en Aiven, `COTIZACION_SECRET` fue configurada en Render y el despliegue de `main` terminó correctamente. El usuario completó una reserva de prueba y verificó variante, extras, precio, duración, aparición en agenda y bloqueo del horario. Esto acredita el flujo funcional básico, no una prueba de carga ni una auditoría de seguridad de producción.


## 10. Tercera iteración: serialización de cambios de disponibilidad

La revisión de los flujos de reservas y configuración encontró una condición de carrera: las reservas y reprogramaciones bloqueaban la fila del prestador, pero los cambios de horario y altas/bajas de bloqueos no siempre adquirían ese mismo bloqueo. Una reserva concurrente podía validar la disponibilidad contra el horario o los bloqueos anteriores mientras el propietario los estaba modificando.

Cambios en la rama:
- Se añadió _bloquear_prestador, que obtiene SELECT ... FOR UPDATE sobre el prestador y valida que pertenezca al negocio autenticado.
- Guardar horarios, crear bloqueos y eliminar bloqueos adquieren ese bloqueo dentro de una transacción.
- Se conserva el orden de serialización de las operaciones de reserva: primero prestador, después recursos dependientes.
- Se añadió una prueba de integración que mantiene el bloqueo SQL del prestador y comprueba que guardar horarios no termina hasta liberar el bloqueo.

**Verificación:** GitHub Actions aprobó los commits de esta iteración, incluidos
`92c68388` (documentación). El workflow ejecutó sintaxis JavaScript, carga del esquema
MySQL y `pytest tests/ -q`. No se ejecutaron pruebas contra Aiven ni se modificó infraestructura.


## 11. Cuarta iteración: cambios de prestador y reservas concurrentes

La revisión de los endpoints de administración detectó que editar un prestador (nombre, estado activo y servicios asignados) todavía no adquiría el bloqueo de fila que utilizan las reservas. Si el propietario desactivaba al profesional o modificaba sus servicios al mismo tiempo que entraba una reserva, ambas operaciones podían avanzar sin una serialización común.

Cambios en la rama:
- `PUT /panel/prestadores/{prestador_id}` adquiere ahora el bloqueo del prestador dentro de su transacción, después de validar que pertenece al negocio.
- Se añadió una prueba de integración que mantiene el bloqueo SQL y verifica que la actualización del prestador espera hasta que se libera.
- La prueba usa la base MySQL de CI; no se conecta a Aiven.

**Verificación:** GitHub Actions aprobó los tres commits de esta iteración:
`f792dad`, `9bac6e2` y `83a47e4`. El workflow ejecutó sintaxis JavaScript,
carga del esquema MySQL y `pytest tests/ -q`.


## 12. Quinta iteración: serialización de cambios del catálogo

Se encontró que las reservas bloqueaban al prestador y consultaban el catálogo, pero las
ediciones simultáneas de servicios, variantes y extras no compartían un bloqueo común.
Esto podía permitir que una reserva leyera una combinación de precio/duración mientras
el propietario modificaba el catálogo.

Cambios en la rama:
- Se añadió `_bloquear_familia_servicio`: identifica la raíz de la familia, bloquea en
  orden estable los prestadores relacionados y después bloquea la raíz y sus variantes.
- Actualizar servicio, crear/actualizar variante y crear/actualizar extra adquieren esos
  bloqueos dentro de una transacción.
- Al confirmar una reserva, `_detalle_paquete(..., bloquear=True)` bloquea primero el
  prestador y después la familia del servicio antes de volver a leer precio, duración y
  extras. La cotización se compara con esos valores actuales antes de insertar la cita.
- Se añadió una prueba de integración que mantiene el bloqueo del prestador y verifica
  que la actualización del servicio espera a que se libere.
- La creación de un servicio principal nuevo no requiere bloquear una familia existente:
  todavía no tiene citas ni asignaciones previas. No se encontraron endpoints de borrado
  físico de servicios, variantes o extras; la baja de servicios se realiza desactivándolos.

**Verificación:** GitHub Actions aprobó los tres commits de esta iteración:
- `51bbedcf42923509c5f529f2f54242a2474ef701`
- `929ef9096f2410f7fb7596a24801cb1e28eade35`
- `7ae6cc8d7edc56e377b3f4f8abda1d72748f2209`

En los tres runs se completaron correctamente la instalación de dependencias, validación
de sintaxis JavaScript, carga del esquema MySQL y `pytest tests/ -q`. No se ejecutaron
pruebas contra Aiven ni se modificó infraestructura.

**Alcance pendiente:** esta serialización reduce carreras entre el catálogo y las reservas,
pero todavía se debe revisar el ciclo completo de cancelaciones/reprogramaciones y las
operaciones del panel, además de deadlocks bajo carga concurrente real. La auditoría no
se considera terminada.


## 13. Sexta iteración: concurrencia de cancelación y reprogramación

La revisión del ciclo de vida de las citas analizó los órdenes de bloqueo de reserva,
cancelación y reprogramación. La cancelación bloquea y actualiza la cita; la reserva y
reprogramación compiten por el bloqueo del prestador antes de validar disponibilidad.
No se identificó un ciclo de espera entre cancelación y reprogramación en los caminos
inspeccionados, aunque la ausencia de deadlocks bajo carga real no queda demostrada.

Se añadieron dos pruebas de integración concurrentes en
`tests/test_citas_publico.py`:

- `test_concurrencia_cancelacion_y_nueva_reserva_no_duplica_horario`: ejecuta a la vez
  la cancelación de una cita y una nueva reserva para el mismo horario; verifica que la
  cita anterior queda cancelada y que no hay más de una cita activa en ese inicio.
- `test_concurrencia_reprogramacion_y_reserva_destino_solo_una_ocupa_horario`:
  enfrenta la reprogramación de una cita con una reserva nueva al mismo destino y verifica
  que solo una operación obtiene éxito y queda una cita activa en el horario.

**Verificación:** el commit `a7061465306edace83b147587c1b4350524cc4dc`
(`test: cubrir concurrencia de cancelación y reprogramación`) fue validado por GitHub
Actions, run `51048932949`. Los pasos de instalación, sintaxis JavaScript, carga del
esquema MySQL y `pytest tests/ -q` finalizaron correctamente.

**Alcance pendiente:** las pruebas cubren intercalados específicos en MySQL de CI; no
sustituyen pruebas de estrés, fallos de conexión, deadlocks inducidos ni verificación
con varias instancias de aplicación. La auditoría continúa abierta.


## 14. Séptima iteración: consistencia administrativa y WhatsApp único

Se corrigió el cambio de vencimiento del superadmin: fecha y plan ahora se escriben en
una única sentencia dentro de una transacción, con rollback ante errores. Se añadió una
comprobación de que el plan queda como `pagado` al modificar el vencimiento. El workflow
de código `35e3d3e` terminó correctamente; el primer workflow de la prueba falló por no
inyectar el fixture SQL y la corrección quedó en una ejecución posterior aún por verificar
en el momento de esta actualización.

La revisión del registro encontró una carrera de unicidad: el backend comprobaba el
WhatsApp con un SELECT previo, pero la tabla `negocios` no tenía una restricción UNIQUE.
Dos altas concurrentes podían superar la comprobación. Se añadió la migración
`010_whatsapp_unico_negocio.sql`, que incorpora un índice UNIQUE permitiendo múltiples
NULL y exige prevalidar duplicados antes de ejecutarse. El registro público y el alta del
superadmin también informan/rechazan números repetidos.

**Estado de la migración 010 (actualizado 22-dic-2026):** el usuario confirmó que
ya fue aplicada manualmente en Aiven. El índice único de WhatsApp está integrado en
el esquema de CI y la suite completa pasó en el workflow `51050930955`:
sintaxis JavaScript, carga del esquema MySQL y `pytest tests/ -q`.


## 15. Octava iteración: integridad multi-tenant de asignaciones

La revisión de `prestador_servicios` encontró que la API validaba que el servicio
perteneciera al negocio del propietario, pero la tabla no conservaba el tenant de la
relación. Sus claves foráneas originales validaban por separado que existieran el
prestador y el servicio, sin impedir que una escritura directa relacionara un prestador
del negocio A con un servicio del negocio B.

Cambios en la rama:
- Se añadió la migración `011_integridad_multi_tenant_asignaciones.sql`. Su
  prevalidación identifica relaciones cruzadas; después agrega `negocio_id`, lo
  completa desde el prestador y crea dos claves foráneas compuestas hacia prestadores
  y servicios.
- El panel y el registro público ahora escriben el tenant explícitamente.
- Las consultas de asignaciones del panel y los flujos públicos de validación de
  servicio ahora unen la relación por negocio, prestador y servicio.
- El esquema aislado de pruebas recrea las FK compuestas y se añadió una prueba que
  intenta insertar una asignación cruzada directamente en MySQL y espera que la base
  la rechace.

**Estado de la migración 011 (22-dic-2026):** el usuario confirmó que ya fue
aplicada manualmente en Aiven. No volver a ejecutarla. CI no ejecuta migraciones
contra la base productiva.

**Verificación:** GitHub Actions aprobó el commit de código 0ef30101 en el run
51053509663: sintaxis JavaScript, carga del esquema MySQL (incluida la migración
011) y pytest tests/ -q finalizaron correctamente. La unión tenant-aware de las
consultas públicas se añadió en un commit posterior y queda pendiente de una nueva
ejecución CI. La auditoría sigue abierta.


## 16. Novena iteración: propiedad de suscripciones push

La revisión de aislamiento detectó que `POST /panel/push/suscribir` usaba
`ON DUPLICATE KEY UPDATE` para cambiar también `negocio_id` y `usuario_id`.
Como el endpoint de push es único, una solicitud con un endpoint ya registrado
podía transferir su propiedad a otro usuario/negocio.

Corrección en la rama:
- El alta intenta insertar sin reasignar propietarios.
- Si el endpoint ya existe, bloquea y consulta su propietario.
- Solo el mismo negocio y usuario pueden renovar las llaves `p256dh` y `auth`.
- Si pertenece a otra cuenta, devuelve 409 y revierte la transacción.
- La lectura del propietario usa cursor diccionario, acorde al acceso por nombres de columna.
- Se añadió una prueba para verificar que un segundo negocio no pueda reclamar
  el endpoint ni cambiar su propietario.

**CI:** la suite que aprobó en el run 51053509663 corresponde a un commit anterior
a esta corrección. Los commits actuales de push y su prueba todavía necesitan una
ejecución CI; no declarar validada esta iteración hasta que pase la suite completa.

## 17. Décima iteración: aislamiento de pruebas push y seguimiento CI

El workflow 51055506435 ejecutó JavaScript, cargó el esquema MySQL y llegó a
`pytest tests/ -q`, pero terminó con 9 fallos y 127 pruebas aprobadas. El patrón
común fue que varios casos reutilizaban el mismo endpoint push fijo en una base de
pruebas compartida durante toda la ejecución. Tras corregir el backend para impedir
que un endpoint cambie de propietario, los casos posteriores ya no podían reclamar
el endpoint residual de un caso anterior. Esto era contaminación entre pruebas, no
un motivo para debilitar el control de propiedad.

Se añadió un fixture autouse en `tests/test_push.py` que limpia las suscripciones
antes de cada caso, conservando la prueba que intenta reclamar el endpoint desde otro
negocio dentro del mismo caso. Commit: `a76fb6a29a8a90682fe92a41de68dd532631e5d2`.

**Estado:** la corrección del fixture está publicada en la rama, pero todavía no hay
un workflow asociado al nuevo commit ni un resultado verde. No considerar validada
esta iteración hasta ejecutar y revisar el workflow completo.

## 18. Undécima iteración: atomicidad al restablecer contraseña desde superadmin

La revisión de `routers/admin.py` confirmó que el restablecimiento actualiza el hash,
incrementa `token_version` y elimina las suscripciones push del dueño dentro de la
misma conexión. Sin embargo, a diferencia de otras operaciones administrativas, el
endpoint no tenía un bloque explícito `except` con `rollback()`. Aunque el cierre de
la conexión normalmente revierte una transacción pendiente, se añadió rollback
explícito para garantizar que un error en cualquiera de los pasos no deje cambios
parciales y para mantener el patrón transaccional consistente.

Commit: `abbc7d2945a6de4589089fa3bc74620675d547b4`.
La prueba existente `test_restablecer_password_cierra_sesiones` cubre revocación de
JWT; `test_restablecer_password_borra_los_avisos_del_dueno` cubre limpieza push.
Pendiente: ejecutar CI en el HEAD actual y añadir una prueba de fallo inducido que
compruebe rollback explícito de esta operación.

## 19. Duodécima iteración: revisión de autenticación y permisos

Se revisaron `auth.py`, `helpers.py`, `routers/admin.py`, las rutas del panel,
los modelos Pydantic y las pruebas administrativas.

Controles confirmados en el código:
- JWT HS256 con expiración; 30 días para cuentas de negocio y 2 días para admin.
- `get_current_user` valida firma/expiración, usuario activo, `token_version`,
  pertenencia al negocio y estado/vencimiento del negocio consultando MySQL.
- El rol efectivo procede de la base, no del claim del token.
- El panel exige `dueno`; las rutas de superadmin exigen `admin`.
- Google ID token valida firma, audiencia, vencimiento y correo verificado; el
  acceso Google de usuario existente se limita a rol `dueno`.
- Cambio de contraseña y restablecimiento administrativo incrementan
  `token_version` y eliminan las suscripciones push del usuario.
- Contraseñas tienen mínimo de 8 y máximo de 72 caracteres en los modelos revisados.

Riesgos/decisiones aún abiertos:
1. Los JWT de negocio duran 30 días y no hay flujo de refresh token/sesiones por
   dispositivo. La revocación por `token_version` reduce el riesgo, pero debe
   definirse una política de duración y renovación antes de escalar el producto.
2. Una `SECRET_KEY` menor a 32 caracteres solo genera advertencia; conviene definir
   una política de rotación y fortalecer la validación sin bloquear producción
   hasta comprobar la longitud de la clave configurada.
3. SlowAPI usa almacenamiento en memoria por proceso; los límites actuales no son
   globales entre varias instancias y se reinician al reiniciar el proceso.
4. Añadir pruebas de fallo inducido/rollback para cambio de contraseña y
   restablecimiento administrativo, además de matriz de permisos por rol para cada
   ruta protegida.

No se identificó en esta lectura una ruta del panel que omita `_require_dueno`, ni
una ruta administrativa que omita `_require_admin`. Esta conclusión corresponde a
la revisión estática de la rama y no sustituye pruebas dinámicas endpoint por endpoint.


## 20. Decimotercera iteración: rollback explícito en operaciones de citas del panel

La revisión transaccional detectó que tres operaciones del panel —cambiar el estado,
crear una cita y reprogramarla— capturaban errores HTTP y de integridad, pero no
tenían un manejador general para excepciones inesperadas. El cierre de la conexión
normalmente revierte una transacción no confirmada, pero no dejaba explícito el
rollback ni registraba el error de forma uniforme.

Cambios en la rama:
- Las tres operaciones ejecutan ahora `rollback()` ante excepciones inesperadas,
  registran el error y responden con HTTP 500 sin exponer detalles internos.
- Se añadió una prueba que induce un fallo al confirmar el cambio de estado y
  comprueba que la transacción se revierte y la cita sigue activa.

Commits:
- `432a008`: rollback explícito en las tres operaciones.
- `2027756`: prueba de rollback inducido.

**Verificación pendiente:** ejecutar y revisar GitHub Actions para el HEAD actual.
La prueba nueva no debe considerarse aprobada hasta que pase la suite completa.

**Revisión de snapshots:** las nuevas reservas guardan el precio en `citas.precio`,
la duración efectiva en `hora_inicio/hora_fin` y cada extra contratado en
`cita_extras` con nombre, precio y minutos. La migración 005 agrega la columna
`precio` y rellena las citas existentes con el precio del servicio al momento de
aplicar esa migración; la columna permanece nullable. Las consultas usan
`COALESCE(c.precio, s.precio)`, así que una fila que llegue a quedar con precio
NULL mostraría el precio actual del catálogo. No se puede conocer el número real
de esas filas sin consultar la base del usuario; Aiven no fue consultado.
Se amplió la prueba de snapshots para cambiar posteriormente el precio/nombre/
duración del servicio extra y comprobar que la cita conserva su importe, hora final
y extra contratado originales.


## 21. Decimocuarta iteración: rollback explícito en bloqueos de agenda

La revisión de las operaciones que modifican disponibilidad confirmó que guardar
horarios ya ejecuta rollback explícito ante excepciones inesperadas. En cambio,
crear y eliminar bloqueos dependían del cierre de conexión para revertir fallos
no controlados.

Cambios en la rama:
- Crear bloqueo ahora captura errores HTTP, revierte la transacción y registra
  excepciones inesperadas con respuesta 500 genérica.
- Eliminar bloqueo aplica el mismo patrón.
- Se añadió una prueba de fallo inducido al confirmar la creación de un bloqueo;
  debe verificar que la fila no quede persistida y que se haya llamado rollback.

La serialización por prestador se conserva: guardar horarios, crear/eliminar
bloqueos y reservar/reprogramar comparten el candado de la fila del prestador.
Guardar horarios sigue reportando las citas activas que quedan fuera del nuevo
horario, sin cancelarlas automáticamente. Crear bloqueos también reporta
conflictos sin cancelar citas.

Commits:
- `46a57b4`: rollback explícito en creación y eliminación de bloqueos.
- `73e2230`: prueba de rollback inducido al crear bloqueo.

**Verificación pendiente:** ejecutar CI sobre el HEAD actualizado. No hay evidencia
de ejecución satisfactoria para estos commits; no declarar la suite aprobada.


## 22. Decimoquinta iteración: rollback en operaciones del catálogo

La revisión de las transacciones del catálogo detectó cinco endpoints que iniciaban
transacción y tomaban candados para proteger reservas concurrentes, pero no tenían
manejo explícito de excepciones ni rollback antes del cierre de conexión:
actualizar servicio, crear/actualizar variante y crear/actualizar extra.

Cambios en la rama:
- Los cinco endpoints ahora revierten ante HTTPException y excepciones inesperadas.
- Los errores inesperados quedan registrados en servidor y se responde con HTTP 500
  genérico, sin filtrar detalles internos.
- Se añadió una prueba que induce fallo al confirmar la actualización de un servicio
  y verifica que nombre, precio, duración y estado permanezcan sin cambios.

El orden de locks existente se conserva: primero se bloquean los prestadores
afectados y después la familia de servicios/variantes. La operación de confirmar
una reserva sigue recalculando el paquete dentro de la transacción, por lo que un
cambio de catálogo no debe colarse entre la validación final y la inserción.

Commits:
- `361bd3c`: rollback explícito en operaciones del catálogo.
- `2f1c4bc`: prueba de rollback inducido al actualizar servicio.

**Verificación:** la suite CI posterior aprobó las pruebas de rollback del catálogo, junto con el resto de la suite (`51060826561`, 142 pruebas aprobadas).

## 23. Decimosexta iteración: límites de catálogo y capacidad del precio histórico

La revisión de los tipos SQL frente a los modelos Pydantic encontró una diferencia: la API validaba precios y duraciones, pero MySQL no imponía los mismos límites para servicios y variantes. Además, citas.precio era nullable y DECIMAL(8,2), aunque un paquete puede contener un servicio y hasta 20 extras. Con el máximo permitido por los modelos, el total teórico es 2,099,979.00, superior a la capacidad de DECIMAL(8,2) (999,999.99). Una combinación válida podía fallar al guardar la cita.

Cambios en la rama:
- Se añadió 012_integridad_precios_y_duraciones.sql con prevalidaciones obligatorias.
- Se agregan restricciones SQL para que servicios/variantes y extras respeten los mismos rangos de precio y duración que sus modelos.
- citas.precio pasa a DECIMAL(10,2) NOT NULL y se protege contra importes negativos.
- Los snapshots de extras conservan restricciones coherentes con los valores que acepta el catálogo. La migración 009 ya impone para extras precios no negativos y duraciones entre 0 y 480 minutos; la 012 añade el límite superior de precio y el múltiplo de cinco. Por ello, no hace falta una migración 013 para esos límites.
- Se añadieron pruebas que intentan escribir valores inválidos directamente en MySQL y comprueban que un precio de paquete superior a 999,999.99 se puede almacenar, mientras NULL y negativos se rechazan.

**Migración 012:** el usuario confirmó que la aplicó manualmente en Aiven sin errores. No fue ejecutada por esta auditoría ni se accedió a la base de producción.

**Verificación CI:** GitHub Actions aprobó el commit `7391ae2` (run `51060826561`): sintaxis JavaScript, carga del esquema completo y `142 passed`, 2 advertencias no bloqueantes. El HEAD actual añade después solo documentación.

## 24. Decimoséptima iteración: protección de citas históricas frente a borrados

La revisión de las relaciones SQL y de las operaciones de catálogo confirma que las citas conservan referencias a negocio, prestador y servicio mediante claves foráneas restrictivas. Las operaciones actuales del panel desactivan elementos del catálogo en lugar de ofrecer borrado físico de prestadores o servicios. La tabla `cita_extras` también referencia la cita con `ON DELETE RESTRICT`; los extras contratados conservan nombre, precio y duración como snapshot.

Se añadió una prueba de regresión que crea una cita y trata de borrar directamente su prestador y servicio. MySQL debe rechazar ambas operaciones y la cita debe permanecer intacta.

Hallazgo adicional: el esquema base permite cascada al borrar negocio sobre tablas operativas, pero la FK de `citas.negocio_id` no tiene `ON DELETE CASCADE`; por ello, un negocio con citas no se puede eliminar físicamente por accidente mediante una simple eliminación de la fila principal. No se identificó una ruta HTTP que borre negocios en el panel/admin revisado.

La protección de históricos estática y por FK es positiva, pero falta probar el ciclo completo de baja/retención de negocio y definir una política formal de conservación/exportación antes de ofrecer borrado de cuentas a clientes.

**Verificación:** la prueba de borrado histórico quedó incluida en la suite aprobada del run `51060826561` (142 pruebas aprobadas). No se ha hecho merge ni despliegue.


## 25. Decimoctava iteración: resiliencia del pool, errores de autenticación y archivos

Se cerraron varios hallazgos de manejo de errores e integridad:

- La carga y eliminación de imágenes ahora hacen rollback explícito ante fallos y registran el error en servidor. Las pruebas verifican aislamiento entre negocios y que un fallo al confirmar no deje cambios parciales.
- La consulta pública de asignaciones ahora une prestadores, servicios y `prestador_servicios` por `negocio_id`, además de filtrar el tenant solicitado.
- El cambio de contraseña del dueño y el restablecimiento por superadmin revierten la transacción ante errores inesperados, registran el incidente y responden con HTTP 500 genérico. Las pruebas inducen un fallo al eliminar suscripciones push y comprueban que hash, `token_version`, push y sesión previa permanezcan consistentes.
- Cuando el pool MySQL agota sus conexiones, FastAPI responde HTTP 503 con `Retry-After: 2` en vez de dejar que la excepción `PoolError` termine como error 500 no controlado. Se añadió una prueba sobre una ruta autenticada que simula el agotamiento.

El pool continúa configurado con ocho conexiones por proceso y espera hasta ocho segundos por una conexión libre. El límite total real depende del número de workers/instancias y de la cuota de Aiven; no se debe aumentar el pool sin calcular ese total. El 503 indica saturación temporal, no sustituye el monitoreo de conexiones ni la optimización de consultas.

**Verificación:** el commit `04de5ce` (run `51062994759`) aprobó CI. La prueba nueva de agotamiento está en `tests/test_pool.py`. GitHub Actions aprobó el commit `402289e` (run `51063880579`): sintaxis JavaScript, carga del esquema MySQL y **147 pruebas aprobadas**, 2 advertencias no bloqueantes. No se ha hecho merge ni despliegue.


## 26. Decimonovena iteración: revisión de cabeceras HTTP

La carpeta `web/` ya incluye `web/_headers` con `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: SAMEORIGIN` y `Permissions-Policy` que deshabilita cámara, micrófono y geolocalización para las páginas estáticas.

No se encontró una política CSP ni HSTS en ese archivo. No se añadieron todavía: CSP requiere inventariar y probar los recursos de Bootstrap/CDN, Google Identity, Google Fonts, scripts y estilos inline y las funciones dinámicas de Cloudflare Pages; una política demasiado estricta podría romper login o el panel. HSTS debe configurarse después de confirmar que todos los dominios públicos relevantes fuerzan HTTPS y revisar el alcance de `includeSubDomains`. También falta comprobar si las respuestas de Pages Functions conservan las cabeceras esperadas y definir cabeceras equivalentes para la API Render.

La ausencia de CSP/HSTS queda como pendiente de endurecimiento, no como vulnerabilidad explotable demostrada. No se cambió infraestructura ni configuración de dominios.


## 27. Vigésima iteración: rate limiting, JWT y matriz de permisos

La revisión confirmó límites explícitos en login/password/Google/registro, cotizaciones, disponibilidad, reservas, operaciones de cita e imágenes. La clave de SlowAPI usa la IP observada por ASGI (`request.client`); no confía en `CF-Connecting-IP` porque el backend se consume directamente en Render. Existe una prueba para evitar que un encabezado falsificable cambie la IP. La cuota diaria de agendar separa por IP y slug de negocio.

Se confirma que SlowAPI usa almacenamiento en memoria por proceso. Los contadores se reinician al reiniciar el proceso y no se comparten entre instancias. Esto queda como limitación conocida antes de escalar horizontalmente; no se agregó Redis ni se cambió la infraestructura.

Se añadieron dos pruebas que firman nuevamente un JWT válido después de manipular claims: una intenta elevar el rol de dueño a admin y otra intenta cambiar el `id_negocio` del token. La API rechaza ambas peticiones (403 y 401, respectivamente), demostrando que el rol se obtiene de MySQL y el tenant del token debe coincidir con el tenant del usuario.

**Verificación:** commit `1698bf6` (run `51064972018`) aprobó sintaxis JavaScript, carga del esquema MySQL y **149 pruebas aprobadas, 2 advertencias**. Las advertencias observadas incluyen deprecaciones de dependencias/acciones y avisos del contenedor de pruebas; no son fallos de las pruebas de aplicación. La documentación operativa de rate limiting y JWT quedó en `docs/seguridad-y-operacion.md`.

Pendiente de decisión antes de escalar: almacenamiento compartido para rate limiting, definición de política de renovación de JWT/sesiones por dispositivo, y verificación de la IP real que Render entrega a ASGI mediante logs de una petición real. No confiar en encabezados proxy hasta confirmar la topología.


## 28. Vigésima primera iteración: cabeceras de seguridad de API y CORS

Se completó la verificación de las cabeceras defensivas incorporadas a las respuestas de FastAPI. El middleware agrega `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY` y `Permissions-Policy: camera=(), microphone=(), geolocation=()`. Una prueba comprueba su presencia tanto en una respuesta normal como en una respuesta 404.

También se añadió una prueba de preflight CORS que comprueba dos escenarios: un origen expresamente permitido recibe respuesta satisfactoria y el encabezado `Access-Control-Allow-Origin` exacto; un origen ajeno recibe rechazo y no obtiene ese encabezado. Esto valida la allowlist configurada para la API, pero no sustituye la comprobación de todos los dominios reales ni la revisión de las respuestas de Cloudflare Pages Functions.

**Verificación CI:** el commit `56e7f50e7256b1fb2401e1a6efa9a1073734a355`, run `51065466309`, completó instalación, validación de sintaxis JavaScript, carga del esquema MySQL y **151 pruebas aprobadas**, con 2 advertencias de dependencias/deprecaciones. También terminaron correctamente los runs `51065348471`, `51065373415` y `51065406652`, correspondientes a los cambios de middleware, prueba de cabeceras y documentación.

**Alcance pendiente:** no se configuraron CSP ni HSTS; tampoco se verificó desde un navegador externo la política efectiva de todos los dominios, subdominios y Pages Functions. La matriz dinámica de autorización por endpoint y el aislamiento multi-tenant exhaustivo siguen abiertos. No se accedió a Aiven ni se modificó Render/Cloudflare.


## 29. Vigésima segunda iteración: protección de enlaces bearer de cita

Se revisó el ciclo público de los tokens de cita. Cada token se genera con
`secrets.token_hex(16)`: 128 bits aleatorios, codificados en 32 caracteres
hexadecimales. La API valida el formato, consulta la cita por token y no devuelve
el teléfono del cliente. Las respuestas de `/cita/{token}` ya llevan
`Cache-Control: no-store, private`, `Pragma: no-cache`,
`Referrer-Policy: no-referrer` y `X-Robots-Tag: noindex, nofollow, noarchive`.

La inspección del frontend encontró que el enlace del cliente transporta el token
en el parámetro `?t=`. La página estática aplicaba `strict-origin-when-cross-origin`,
que permite enviar la URL completa como Referer en solicitudes del mismo origen.
Se añadió `<meta name="referrer" content="no-referrer">` a `web/cita.html`
y una prueba estática en `tests/test_pool.py` para impedir que se retire esa
protección accidentalmente.

**Verificación:** los commits `a9c3f73` (protección HTML) y `2aa3b32`
(prueba) dispararon los runs `51069037107` y `51069046487`. Ambos quedaron
en cola al registrar esta actualización; no se declara todavía aprobada la suite.

**Riesgos y decisiones pendientes:**
- El token sigue siendo una credencial bearer: quien tenga el enlace puede consultar
  datos de la cita y, mientras siga activa y no haya comenzado, cancelarla o reprogramarla.
- No existe expiración ni revocación independiente del token en el esquema actual.
  Los enlaces de citas pasadas/canceladas pueden seguir consultando su información
  mediante `GET /cita/{token}`; el frontend solo deja de mostrarlos en «Mis citas».
- El token permanece en la ruta de las solicitudes API y en el query string de la
  página. La política no-referrer reduce su propagación como encabezado, pero no
  elimina su presencia de URLs, historial del navegador ni posibles logs de acceso.
- No se añadió una expiración arbitraria: definir cuánto tiempo debe conservarse el
  acceso posterior a una cita y cómo revocar enlaces requiere una política de producto
  y privacidad. Evaluar un mecanismo de revocación/rotación y minimización de logs
  antes de comercialización.

No se ejecutaron migraciones ni se modificó Aiven, Render o Cloudflare.


## 30. Vigésima tercera iteración: redacción de tokens en logs de errores

La revisión de observabilidad detectó que el manejador global de agotamiento del
pool MySQL registraba `request.url.path`. En las operaciones públicas de cita,
la ruta incluye el token bearer de 128 bits, por lo que un error de saturación
podía copiar esa credencial a los logs de aplicación.

Se añadió `_ruta_segura_para_log` en `main.py`: cuando la ruta empieza por
`/cita/`, sustituye el segmento de token por `[TOKEN]` antes de escribir el
warning. Se agregó `test_logs_de_pool_no_exponen_tokens_de_cita`, que provoca
un PoolError en la consulta de una cita y verifica que el token no aparezca en
el log y que la ruta redactada sí quede registrada.

**Verificación pendiente:** el commit `0e482f4` disparó el run
`51069886639`; al documentar este cambio, GitHub Actions todavía estaba
inicializando el contenedor. No se declara aprobado hasta que finalice.

**Límite del control:** esta corrección cubre el log explícito del manejador
PoolError de la aplicación. No demuestra que los logs de acceso de Uvicorn,
Render, proxies o plataformas externas omitan la URL completa. Es necesario
revisar su configuración antes de considerar resuelta la exposición de tokens
en observabilidad. No se modificó infraestructura.


## 31. Vigésima cuarta iteración: límites de longitud en teléfonos de entrada

Los modelos públicos normalizaban el teléfono con una expresión regular, pero el
campo no imponía longitud máxima antes de ejecutar esa normalización. Se agregó
`max_length=32` a los teléfonos de reserva pública, citas creadas desde el panel
y listas de bloqueo. El margen conserva números mexicanos habituales con lada,
prefijo +52, espacios, paréntesis y guiones, sin aceptar cadenas arbitrariamente
largas.

Se amplió `test_telefono_invalido` con una entrada de 100 caracteres, que debe
ser rechazada por validación Pydantic (422) antes de ejecutar la lógica de negocio.

**Verificación pendiente:** commits `35dcce1` y `4160542`; la suite de CI para
la rama todavía no ha concluido. No se declara aprobado hasta revisar Actions.


## 32. Vigésima quinta iteración: optimización del límite de citas por cliente

La consulta que limita a dos citas próximas por WhatsApp filtraba por negocio,
teléfono y estado, pero aplicaba `TIMESTAMP(fecha, hora_inicio)` sobre columnas
de la tabla. Esa expresión dificulta que MySQL aproveche un índice de rango para
la fecha/hora y el índice base por teléfono no separa primero el tenant.

Se reescribió la comparación como tupla `(fecha, hora_inicio) > (?, ?)`, usando
la fecha y hora local de `ahora_mx()`. Se añadió la migración
`db/migraciones/013_indice_limite_citas_cliente.sql`, que crea el índice
compuesto `(negocio_id, cliente_telefono, estado, fecha, hora_inicio)`.

**Estado operativo actualizado (22-dic-2026):** el usuario confirmó que la
migración 013 ya fue aplicada manualmente en Aiven. No volver a ejecutarla ni
generar una migración duplicada. La suite CI carga el esquema aislado y todas las
migraciones del repositorio; no se conecta a Aiven. Queda pendiente medir con
`EXPLAIN` el plan de la consulta en la base local o en un entorno aislado, sin
hacer cambios operativos en la base compartida.


### Aislamiento del candado MySQL por esquema

Se cerró además una posibilidad de contención innecesaria: `GET_LOCK` tiene
ámbito global del servidor MySQL, no del esquema. El nombre del candado ahora
incluye en su huella el esquema activo, el negocio y el teléfono. El nombre
resultante mide 63 caracteres, dentro del máximo de 64 de MySQL, sin revelar
el número telefónico ni depender de que los IDs de negocio sean distintos
entre esquemas. La liberación explícita en `finally` se conserva.



## 33. Vigésima sexta iteración: validación de disponibilidad pública y paquetes

La revisión de `GET /publico/{slug}/horas_libres` encontró que la rama sin
cotización llamaba a `_duracion_servicio`, que validaba tenant y asignación,
pero no aplicaba la regla de selección obligatoria de variante que sí aplica
`_detalle_paquete` al cotizar y reservar. Por ello, una petición directa podía
mostrar horarios para el servicio padre aunque el catálogo exigiera elegir una
variante. Además, una cotización firmada y todavía vigente podía seguir mostrando
horarios después de desactivar el prestador/servicio o modificar sus precios.

Se cambió la ruta para reutilizar `_detalle_paquete` tanto con cotización como
sin ella. La disponibilidad ahora vuelve a comprobar prestador activo, servicio
activo, pertenencia al negocio, asignación, variante y extras. Si el contenido
del catálogo ya no coincide con la cotización firmada, devuelve conflicto y pide
cotizar de nuevo; no confunde una firma válida con autorización para usar un
catálogo que ya cambió.

Se agregaron pruebas negativas para: servicio padre con variantes sin selección,
servicio desactivado después de cotizar y extra perteneciente a otro negocio.
La implementación está en el commit `c855ca6` y las pruebas en
`c984361`, ambos en `evolucion-profesional-agenda-ya`.

**Verificación:** el run `51073451886` aprobó CI para la redacción de tokens
en los access logs de Uvicorn. Los runs `51074017701` (cambio de disponibilidad,
`c855ca6`) y `51074041920` (pruebas negativas, `c984361`) terminaron en
success; ambos completaron instalación, validación JavaScript, carga del esquema
MySQL y pytest.

No se creó migración, no se modificó Aiven/Render/Cloudflare y no se tocó
`main`. El bloque de respaldos y recuperación continúa reservado para el final
de la auditoría.



## 34. Vigésima séptima iteración: coherencia de variantes en el panel del negocio

La revisión del flujo de «Nueva cita» desde el panel detectó tres inconsistencias:
el selector ofrecía el servicio padre aunque tuviera variantes activas; el filtro
de prestadores solo reconocía la asignación directa a la variante y no heredaba
la asignación al servicio padre; y `GET /panel/horas_libres` calculaba la duración
con una validación distinta a la de creación de citas.

Se ajustó el panel para mostrar las variantes activas como opciones seleccionables
cuando el servicio padre tiene variantes, heredar la asignación de prestadores al
servicio padre y conservar esa relación al cambiar la selección. Las variantes
cuyo servicio padre está inactivo no se muestran. En backend, la consulta de horas
para una cita nueva usa `_detalle_paquete`, la misma validación de servicio,
variante, prestador y tenant usada al reservar.

Para reprogramar una cita existente se conserva su duración histórica. Se valida
que el `cita_id` pertenezca al negocio, al prestador y al servicio solicitados;
un ID inexistente devuelve 404 y una cita ajena a la selección devuelve 422.
Así se evita excluir por accidente otra cita de la lista de ocupación.

Pruebas nuevas: servicio padre con variantes no se puede reservar directamente;
variante hereda asignación del prestador; `cita_id` no se puede reutilizar con
otro servicio. Commits principales: `fb4d1d7`, `d60da69`, `08fd6e5`,
`336b564` y `3f76677`.

**Verificación:** los runs `51074399407`, `51074419705`, `51074440983`,
`51074488664` y `51074728166` terminaron en success. El último run validó
también el commit `3f76677`, con sintaxis JavaScript, esquema MySQL y pytest
completados. El commit documental posterior `8c879ff` disparó el run
`51075024701`, que estaba en cola/inicialización al actualizar esta nota.

No se agregó migración ni se modificó Aiven, Render o Cloudflare. No se tocó
`main`. Respaldos y recuperación siguen reservados para el último bloque.



## 35. Vigésima octava iteración: auditoría del ciclo de vida JWT y sesiones

Se revisó el emisor de tokens, la dependencia `get_current_user`, el login
con contraseña, el acceso con Google, el cambio de contraseña y el flujo
frontend de cierre de sesión.

**Controles existentes confirmados:**
- JWT firmado con HS256 y expiración validada por la librería.
- Tokens de negocio con vigencia de 30 días; token de admin con vigencia de
  2 días.
- Cada petición privada consulta al usuario activo y compara `token_version`
  y `negocio_id` contra MySQL. El rol efectivo se obtiene de la base, no del
  claim JWT.
- El cambio de contraseña incrementa `token_version`, devuelve un token nuevo
  para el dispositivo actual y hace inválidos los tokens anteriores en todos
  los dispositivos. La limpieza de suscripciones push forma parte de la misma
  transacción.
- El frontend elimina el token local al cerrar sesión, pero ese acto por sí
  solo no revoca la credencial en el servidor.

**Riesgos y decisiones pendientes:**
1. No existe refresh token ni renovación silenciosa. Al expirar, el dueño debe
   autenticarse de nuevo.
2. No existe tabla de sesiones por dispositivo, identificador de sesión ni
   revocación individual. `token_version` solo permite revocación global por
   usuario; no se puede cerrar un dispositivo perdido sin cerrar los demás.
3. El cierre de sesión actual es local: si alguien copia el JWT antes de cerrar,
   puede seguir utilizándolo hasta su expiración, salvo que se cambie la
   contraseña, se desactive la cuenta o se incremente `token_version` por otro
   procedimiento.
4. La vigencia de 30 días para dueños es larga para un bearer token sin
   revocación individual. No se acortó arbitrariamente para no interrumpir
   sesiones de producción; se debe decidir política de duración y UX antes de
   introducir sesiones/refresh tokens.
5. La clave JWT menor de 32 caracteres solo genera advertencia. La política de
   rotación/validación estricta de `SECRET_KEY` en producción sigue pendiente.
6. El claim `rol` existe en el token para que el frontend decida qué pantalla
   mostrar, pero no es autoridad de permisos. Los endpoints vuelven a consultar
   el rol desde MySQL.

**Decisión de arquitectura:** no añadir aún refresh tokens ni tabla de sesiones.
Requiere diseñar rotación de refresh token, detección de reutilización, caducidad,
revocación, recuperación ante pérdida de dispositivo y migración de esquema.
Se reserva para una iteración explícita después de cerrar el inventario de
seguridad de autenticación. No se cambió código ni se creó migración en esta
iteración.



## 36. Vigésima novena iteración: límites de abuso y rate limiting

Se inspeccionaron los decoradores SlowAPI y las rutas de autenticación, registro,
catálogo público, cotización, disponibilidad, reserva y gestión pública de citas.
También se verificó la función de clave IP y el punto de montaje del middleware.

**Límites encontrados en el código:**
- Límite general: 300 solicitudes/minuto por IP y proceso.
- Login y Google: 10/minuto por IP.
- Cambio de contraseña: 5/minuto por IP.
- Registro Google: 5/día por IP.
- Ficha pública: 60/minuto; imágenes e iconos: 120/minuto.
- Cotización pública: 30/minuto; disponibilidad pública: 60/minuto.
- Reserva pública: 10/minuto y 20/día por combinación IP + slug de negocio.
- Consulta de cita por token: 30/minuto; disponibilidad para reprogramar:
  60/minuto; cancelar y reprogramar: 10/minuto.
- El panel y las rutas administrativas requieren JWT; heredan el límite general.

**Hallazgos importantes:**
1. SlowAPI utiliza almacenamiento en memoria por defecto. Los contadores se
   reinician al reiniciar el proceso y no se comparten entre workers/instancias.
   Por tanto, los límites no representan una cuota global ni garantizan un
   máximo diario real cuando Render escala o reinicia.
2. El límite diario de reservas se calcula por IP + slug, no por negocio total.
   Reduce automatización simple desde una misma IP, pero se puede eludir con
   rotación de IP. No debe presentarse como protección contra bots distribuidos.
3. Las rutas de gestión de cita limitan por IP, no por token. Es una barrera
   básica frente a abuso repetitivo, no una cuota por credencial.
4. El registro Google ya tiene límite 5/día por IP; no se encontró una ruta de
   registro público sin límite específico.
5. La IP se obtiene de `request.client` mediante `get_remote_address`. No se
   confía en `CF-Connecting-IP`, que sería falsificable mientras el API no
   tenga una cadena de proxy confiable configurada.

**Decisión:** no agregar Redis ni cambiar la infraestructura sin autorización.
No cambiar ahora límites para evitar bloquear clientes legítimos por tráfico
compartido (por ejemplo, redes móviles o Wi-Fi de un local). El diseño para
producción multi-instancia deberá definir backend compartido de rate limiting,
límites por operación y por tenant, reglas para IP de proxy confiable, métricas
de rechazos 429 y una estrategia de respuesta ante saturación.

No se agregó migración ni se modificó código o infraestructura en esta
iteración. La limitación se registra como riesgo operativo abierto, no como
protección distribuida resuelta.



## 37. Trigésima iteración: superficie pública y validación de entradas

Se revisaron las respuestas de `GET /publico/{slug}`, cotización, disponibilidad,
reserva, imágenes e iconos, así como los endpoints de consulta, cancelación y
reprogramación mediante token.

**Datos públicos:** la ficha devuelve nombre y datos de contacto/comerciales
del negocio (WhatsApp, Instagram, dirección), apariencia, catálogo, precios,
duraciones, extras, nombres e IDs de prestadores/servicios y días trabajados.
Estos datos alimentan la página pública de reservas y no incluyen correo del
dueño, hash de contraseña, teléfonos de clientes ni información privada de
citas. Confirmar que cada negocio entiende que WhatsApp/dirección/Instagram
son visibles al publicar la página.

**Controles positivos encontrados:**
- El token de cita exige exactamente 32 caracteres hexadecimales minúsculos
  mediante validación de ruta; se genera como token aleatorio de 128 bits.
- Los IDs de prestador, servicio y extras se validan siempre contra el negocio
  resuelto por slug; los extras están limitados a 20 por cotización.
- El token de cotización tiene límite de entrada de 8192 caracteres y se valida
  con firma/expiración; el servidor recalcula paquete, precio y duración.
- Nombre, teléfono, hora, precio, duración y textos del catálogo tienen límites
  y validadores Pydantic; el teléfono se normaliza a 10 dígitos.
- Las imágenes públicas se sirven por tipo permitido y tenant; al reemplazarlas
  se genera URL con parámetro de versión aleatorio, evitando reutilizar la URL
  cacheada anterior aunque la respuesta tenga cache de larga duración.

No se identificó en esta lectura una exposición accidental de datos privados
en la ficha pública ni un bypass evidente de tenant en estas rutas. Esto no
sustituye fuzzing, pruebas de carga ni una revisión dinámica completa. La
visibilidad de datos de contacto en la página pública es una decisión de
producto que debe permanecer controlada por la configuración del negocio.

No se hizo cambio de código ni migración en esta iteración.

## 38. Infraestructura, despliegue y operación

### Evidencia inspeccionada en la rama

- El árbol Git recursivo de la rama contiene 94 archivos. No aparecen `render.yaml`, `Dockerfile`, `wrangler.toml` ni un manifiesto de despliegue equivalente. La configuración efectiva de Render y Cloudflare Pages no puede verificarse solo desde el repositorio; debe revisarse en sus paneles, sin modificarla.
- `main.py` expone `GET /`, que devuelve una respuesta estática, y `GET /salud`, que abre una conexión MySQL y ejecuta `SELECT 1`.
- Por su comportamiento, `/` sirve como comprobación básica de vida del proceso y `/salud` como comprobación de disponibilidad de la dependencia MySQL. `/salud` devuelve 503 ante fallos de conexión y registra la excepción.
- `database.py` configura un pool de 8 conexiones por proceso, `connection_timeout=10`, reset de sesión y una espera de hasta 8 segundos cuando el pool está agotado. El límite teórico de conexiones de la aplicación es 8 × procesos/instancias; el número real de procesos y la cuota contratada de Aiven no se pueden deducir del código.
- El logger de aplicación usa formato de texto simple. No se encontró integración versionada de métricas, tracing distribuido, alertas de errores ni identificador de correlación por petición.
- Las Pages Functions consultan la API con timeout de 8 segundos para generar vista previa social y manifiesto dinámico; ante error o API dormida regresan contenido genérico.
- Web Push se ejecuta como tarea posterior y se trata como mejor esfuerzo; no hay cola persistente ni reintento durable.
- No se encontró un scheduler/cron de recordatorios dentro del repositorio. Los recordatorios al cliente continúan siendo enlaces de WhatsApp preparados para envío manual. Cualquier monitor externo de disponibilidad o keep-alive se administra fuera del repositorio.

### Hallazgos y decisiones

1. **Separar vida de proceso y disponibilidad de dependencias en el monitoreo.** No usar `/salud` para diagnosticar exclusivamente si el proceso está vivo: un 503 puede significar caída o saturación de MySQL. Mantener la semántica actual por compatibilidad; documentar `/` como liveness y `/salud` como readiness.
2. **Dimensionar el pool antes de escalar.** No aumentar el pool ni workers por intuición. Calcular `8 × workers × instancias`, sumar conexiones de herramientas y otros proyectos de la instancia Aiven compartida, y comparar con la cuota real.
3. **La configuración del proveedor no está auditada.** Confirmar en Render el comando de arranque, workers, health-check path, política de reinicios, variables y eventos de despliegue; en Cloudflare Pages, branch de producción, build/output, variables de Functions, dominios y reglas. Esta auditoría no accedió ni cambió esos paneles.
4. **Observabilidad limitada.** Antes de comercializar a escala, definir alertas mínimas para disponibilidad HTTP, tasa de 5xx/429, latencia, agotamiento de pool y errores push. No se introduce un proveedor de pago sin comparar costo y necesidad.
5. **Notificaciones no equivalen a mensajería garantizada.** Web Push es best-effort y no dispone de cola persistente; WhatsApp al cliente sigue siendo manual. No anunciar recordatorios automáticos.
6. **No hay cron de negocio versionado.** El keep-alive externo no debe confundirse con un scheduler para citas ni con monitoreo integral.

### Estado

Esta iteración es una auditoría estática/documental. No se hicieron cambios en Render, Cloudflare ni Aiven; no se ejecutaron pruebas contra producción ni se alteró la topología. Quedan pendientes la verificación de configuración privada de proveedores, métricas/alertas, cálculo de conexiones con cuotas reales y pruebas de degradación controladas en entorno aislado.


## 39. Entrega de notificaciones push y navegación PWA

### Evidencia

- Los endpoints de reserva, cancelación y reprogramación agregan funciones de `push.py` mediante `BackgroundTasks` de FastAPI. La tarea se ejecuta en el mismo proceso después de enviar la respuesta; no se persiste en una cola externa.
- `push.py` consulta las suscripciones del negocio, envía los avisos de forma secuencial y configura un timeout de 10 segundos por dispositivo. Una falla en un dispositivo no impide intentar los siguientes, pero una lista grande puede prolongar el trabajo posterior a la respuesta.
- Las suscripciones que reciben HTTP 404 o 410 se eliminan. Otros errores se registran y no se reintentan de forma durable.
- Si Render reinicia o termina el proceso mientras una tarea está pendiente, el aviso puede perderse. La cita ya guardada no se revierte, por lo que la notificación no es garantía transaccional.
- El service worker ya navega una ventana existente al destino incluido en la notificación antes de enfocarla; si no hay ventana, abre el destino. Este comportamiento se corrigió en el commit `35245ed3`.

### Decisión

No incorporar todavía Redis, Celery ni otro proveedor de colas. Para el volumen actual, la solución más sencilla puede ser suficiente, siempre que el producto comunique que las notificaciones son informativas y no garantizadas. Si el volumen de suscripciones o la importancia operativa exige entrega durable, diseñar una cola persistente con reintentos acotados, idempotencia, caducidad y métricas; evaluar su costo antes de adoptarla.

### Validación pendiente

Probar manualmente en Android/iOS y escritorio: notificación con la app cerrada, con una ventana abierta en otra ruta, con varias ventanas y con permiso revocado. Confirmar que la URL de destino solo permite rutas internas confiables. No se ha realizado una prueba de entrega real a proveedores push en esta auditoría.


## 40. Ciclo de vida del pool y limpieza de conexiones

### Evidencia

- `database.py` crea un `MySQLConnectionPool` de 8 conexiones por proceso, con `pool_reset_session=True`, `connection_timeout=10` y una espera acotada de hasta 8 segundos cuando `get_connection()` lanza `PoolError`.
- El conector devuelve conexiones pooled al pool mediante `close()`. No se implementa un retry automático de consultas/transacciones ante desconexiones; esto es deliberado porque repetir una operación cuyo resultado quedó incierto podría duplicar efectos o romper la atomicidad.
- `get_connection()` del pool administra la disponibilidad/reconexión de conexiones al solicitarlas; una conexión que se pierde durante una consulta no se recupera de forma transparente por la aplicación. La petición debe fallar y la operación transaccional debe aplicar rollback cuando corresponda.
- Se detectó un defecto concreto en `GET /salud`: si `cursor.close()` fallaba, la ejecución del `finally` impedía llamar a `conn.close()`, reteniendo potencialmente una conexión del pool. Además, el error de limpieza podía convertir una comprobación cuyo `SELECT 1` había funcionado en un error HTTP.
- Se corrigió el health check para intentar cerrar cursor y conexión de forma independiente, registrar errores de limpieza y garantizar el intento de devolución de la conexión aunque falle el cierre del cursor. Se agregó una prueba que simula exactamente ese fallo.
- El cierre de recursos en el resto de rutas utiliza numerosos bloques `finally` con cierres consecutivos. La revisión estática detecta el mismo patrón potencial si un cierre lanza una excepción; todavía no se ha hecho una conversión global ni se afirma que todos esos bloques estén protegidos.

### Decisiones y límites

1. No añadir retry automático de escrituras ni transacciones ante errores de red sin una estrategia de idempotencia y verificación del resultado.
2. Mantener el tamaño del pool y los timeouts actuales hasta medir consumo y concurrencia reales; no cambiar límites de Aiven ni Render.
3. En una siguiente iteración revisar por grupos los bloques de limpieza de rutas, priorizando operaciones transaccionales y endpoints de mayor tráfico, con pruebas que demuestren el fallo antes de modificar.
4. No ejecutar pruebas contra Aiven de producción ni alterar infraestructura. Las pruebas del pool deben correr únicamente contra la base aislada de CI o local.

### Estado

Corrección del health check y prueba de regresión incorporadas en la rama. La revisión de cleanup de todas las rutas y las pruebas de desconexión/deadlock bajo carga continúan pendientes.


## 41. Limpieza de cursores y devolución de conexiones

La inspección de los bloques `finally` encontró un patrón repetido en endpoints
públicos, panel, administración, registro y autenticación: se llamaba primero a
`cursor.close()` y después a `conexion.close()` sin aislar los errores. Si el
cierre del cursor lanzaba una excepción, Python interrumpía el bloque `finally`
y no se ejecutaba la devolución de la conexión al pool. Bajo fallos de lectura o
resultados pendientes, esto podía reducir gradualmente la capacidad disponible y
terminar en respuestas 503 por agotamiento.

Se centralizó la limpieza en `database.cerrar_recursos(cursor, conexion)`.
El helper intenta ambas operaciones de forma independiente y registra los fallos.
Se aplicó a los endpoints revisados de `routers/publico.py`, `routers/panel.py`,
`routers/admin.py`, `routers/registro.py` y `auth.py`, además de las operaciones de
suscripciones de `push.py` y el script `crear_admin.py`. La liberación del candado
MySQL de límite de cliente conserva su manejo específico antes de llamar al helper.

Se añadieron pruebas aisladas que simulan una excepción al cerrar el cursor y otra
al devolver la conexión. La primera verifica que aun así se intente devolver la
conexión; la segunda verifica que el error quede registrado sin ocultar la operación
que ya terminó.

**Límite:** no se fuerza un fallo real de red ni un reset de sesión fallido contra
Aiven. Si `conexion.close()` también falla, el helper lo registra, pero no puede
garantizar que el pool haya recuperado esa conexión. La auditoría del ciclo de vida
del pool continúa abierta.
 

## 42. Manejo de errores durante rollback

Se detectó que las llamadas directas a `conexion.rollback()` dentro de manejadores
de excepciones podían lanzar una segunda excepción y ocultar el error original.
Se incorporó `revertir_transaccion`, aplicado a las rutas transaccionales de público,
panel, administración, autenticación y registro. Si rollback falla, se registra el
error y se conserva la excepción/respuesta original. Se añadieron pruebas aisladas
para rollback exitoso y fallido.

No se implementan reintentos automáticos. Si se pierde la conexión durante
`commit()`, el cliente puede no saber si MySQL confirmó la operación; reintentar
sin una clave de idempotencia o consulta de reconciliación podría duplicar efectos.
La política de recuperación de esos resultados inciertos permanece pendiente.


## 43. Comportamiento del conector MySQL 9.6.0 al devolver conexiones

### Evidencia de versión

El proyecto fija `mysql-connector-python==9.6.0`. Se inspeccionó el código fuente publicado para esa versión, sin modificar ni parchear la dependencia:

- `PooledMySQLConnection.close()` intenta ejecutar `reset_session()` cuando `pool_reset_session=True`.
- La devolución al pool está dentro de un bloque `finally`: aunque `reset_session()` lance una excepción, el conector igualmente intenta agregar la conexión a la cola y desvincularla del wrapper.
- Al pedir una conexión, `MySQLConnectionPool.get_connection()` comprueba `is_connected()` y la versión de configuración. Si la conexión aparece desconectada, intenta `reconnect()`; si el socket sigue conectado, no vuelve a ejecutar `reset_session()`.
- Por tanto, un error al resetear una sesión no implica necesariamente que la conexión sea descartada. Si el reset falla mientras el socket permanece aparentemente conectado, el conector puede devolverla al pool sin una segunda limpieza. No se ha reproducido este escenario contra un servidor MySQL real.

### Impacto y controles

Un reset correcto limpia el estado de sesión al devolver la conexión. Si falla, existe un riesgo condicionado de que estado de sesión asociado a esa conexión sobreviva a su reutilización; entre los estados relevantes están variables de sesión, transacciones pendientes y bloqueos consultivos. Las rutas deben continuar liberando explícitamente los bloqueos que adquieren y evitando depender de estado persistente entre peticiones.

No se debe llamar a métodos privados del conector ni cambiar la dependencia para descartar conexiones sin una prueba reproducible y un diseño compatible con el pool. La respuesta actual es registrar los fallos de devolución, mantener los cierres explícitos de bloqueos y realizar pruebas aisladas de fallos de reset antes de decidir una mitigación.

### Transacciones y commits inciertos

- Las rutas transaccionales usan commits explícitos; los errores previos a la confirmación intentan rollback mediante `revertir_transaccion`.
- Un error de red durante `commit()` puede dejar un resultado incierto: el servidor puede haber confirmado la transacción aunque el cliente no haya recibido la confirmación.
- No añadir reintentos automáticos de reservas, cancelaciones, reprogramaciones ni otras escrituras. Para resolver resultados inciertos se necesitaría una clave de idempotencia persistida y/o una consulta de reconciliación que permita determinar el estado final sin duplicar efectos.
- No se realizaron pruebas de desconexión real, reset fallido ni deadlock contra Aiven. Cualquier prueba de ese tipo debe ejecutarse en una base local o de CI aislada.

### Estado

Análisis de código fuente de la versión fijada y documentación completados. La reproducción controlada del fallo de reset y el diseño de reconciliación de commits inciertos permanecen pendientes. La validación aislada de deadlock y lock wait timeout se documenta en la sección 44. El bloque de respaldos y recuperación sigue reservado para el final de la auditoría.


## 44. Deadlocks y tiempos de espera de bloqueos MySQL

### Hallazgo y tratamiento

MySQL comunica deadlock mediante el código `1213` y lock wait timeout mediante `1205`. Antes de este ajuste, varios manejadores genéricos de operaciones transaccionales convertían ambos casos en HTTP 500, aunque son situaciones de contención que pueden ser temporales.

Se añadió `database.es_error_bloqueo_mysql()` y se actualizó el manejo de excepciones de las operaciones transaccionales revisadas en público, panel, administración, registro y cambio de contraseña:

- Intentar rollback mediante `revertir_transaccion()`.
- Responder HTTP 503 con `Retry-After: 2` y un mensaje genérico cuando el error sea 1205 o 1213.
- Mantener el manejo HTTP 500 para otros errores.
- No reintentar la operación automáticamente. El cliente puede decidir volver a intentar; un error durante commit sigue siendo un caso distinto y potencialmente incierto.

Las dos rutas de gestión de imágenes del panel también aplican esta respuesta; se añadieron pruebas HTTP que inducen un error 1213 durante `commit()`, comprueban el 503 y verifican que se intente rollback.

### Orden de bloqueos revisado

Se inspeccionaron los caminos principales:
- Reservas públicas y del panel: prestador, familia servicio/variantes, después el bloqueo consultivo por cliente cuando aplica y finalmente inserción de cita.
- Reprogramación: prestador antes de bloquear la cita.
- Horarios y bloqueos: prestador antes de modificar disponibilidad.
- Cambios de servicio/variantes/extras: prestadores afectados ordenados por ID antes de bloquear la familia de servicios ordenada por ID.
- Cancelación y cambio de estado de cita: bloquean la cita y no adquieren posteriormente el bloqueo del prestador, por lo que no se observó un ciclo inverso en esos caminos revisados.

Este análisis estático no demuestra ausencia de deadlocks bajo todas las combinaciones concurrentes.

### Pruebas y limitaciones

La validación cubre tres niveles: (1) prueba unitaria para identificar 1205 y 1213 sin confundir otros errores; (2) pruebas de integración en el MySQL aislado de CI que provocan un deadlock real (1213) y un lock wait timeout real (1205); y (3) pruebas HTTP de las rutas de subir y quitar imágenes que inducen un 1213 durante commit y verifican 503 más `Retry-After: 2` y rollback. La suite completa de CI terminó correctamente en el commit `dd93060844583060ba02f220ccf47e413667c787`. La respuesta HTTP de cada una de las demás rutas no se ha inducido individualmente; se revisó estáticamente su tratamiento de excepciones. No se usó Aiven ni se hicieron pruebas de estrés contra producción.



## 45. Inventario previo a CSP y HSTS

### Estado observado

Se revisaron las páginas HTML, los scripts del frontend y `web/_headers` en la rama de auditoría. No se modificó la política de cabeceras ni se activó CSP/HSTS en este bloque.

`web/_headers` contiene actualmente `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: SAMEORIGIN` y `Permissions-Policy` que deshabilita cámara, micrófono y geolocalización. No contiene `Content-Security-Policy` ni `Strict-Transport-Security`.

### Dependencias externas encontradas

- Google Fonts: `fonts.googleapis.com` y `fonts.gstatic.com` en la portada; la página pública de cita también construye una URL de Google Fonts según la plantilla elegida.
- jsDelivr: Bootstrap 5.3.0, Bootstrap Icons 1.11.3 y Coloris 0.25.0 en el panel; Bootstrap y Bootstrap Icons en superadmin; Bootstrap Icons en la página de cita.
- Google Identity Services: script `https://accounts.google.com/gsi/client` en el panel. Su flujo requiere revisar también los orígenes de iframe/conexión que utiliza Google.
- cdnjs: QRCode.js 1.0.0 en el panel.
- La API principal está en `https://agenda-ya-api-epsh.onrender.com`; desarrollo local utiliza localhost.

Los enlaces a WhatsApp, Instagram y Google Maps son destinos de navegación construidos por la aplicación; no justifican por sí solos permitir esos dominios en `connect-src`. Los recursos que realmente se cargan como scripts, hojas de estilo, fuentes, imágenes, frames o conexiones deben clasificarse por directiva.

### Bloqueadores de una CSP estricta

El recuento de 72/23/9 atributos de evento y la presencia de scripts/estilos inline corresponden a esta fotografía inicial y quedaron superados por las migraciones documentadas en las secciones 46–49. En el estado actual de la rama, las cinco páginas HTML principales no contienen atributos de evento, atributos `style` ni bloques `<script>` inline. Los listeners asignados desde JavaScript (por ejemplo `img.onload`) no son atributos inline.

### Bloqueadores actuales de CSP

La migración de handlers y extracción de estilos ya está hecha, pero CSP sigue pendiente por razones distintas:

- Confirmar en navegador/preview los orígenes reales que necesita Google Identity Services, Coloris, QRCode.js, Bootstrap, fuentes, imágenes y PWA.
- Las variables CSS dinámicas y Coloris todavía justifican una excepción temporal de `style-src-attr 'unsafe-inline'` en rutas concretas; no es una autorización de scripts inline.
- Las imágenes de negocio ya se limitan al origen de la API y a rutas propias; la futura `img-src` puede usar `'self'`, `blob:` y el origen exacto de la API.
- Hace falta definir y probar un receptor/procedimiento útil de informes CSP antes de activar `Content-Security-Policy-Report-Only`.

### Próximos pasos técnicos

1. Probar en preview las respuestas de Pages Functions, login Google, panel, Coloris, QR, carga/preview de imágenes, PWA, reserva pública y gestión de cita.
2. Definir destino, retención y límites antiabuso para los informes CSP; después habilitar Report-Only por ruta y revisar violaciones.
3. Aplicar HSTS solo después de confirmar los dominios HTTPS que controla el proyecto y probar cada host por separado. La cabecera de Cloudflare Pages no configura automáticamente HSTS para la API alojada en Render. No añadir `includeSubDomains` ni `preload` sin verificar todos los subdominios y su cobertura HTTPS.

### Decisión y límites

No se modificó `web/_headers`, no se cambió configuración de Cloudflare ni Render y no se afectó producción. CSP/HSTS siguen pendientes, no se presentan como corregidos. El bloque de respaldos y recuperación continúa reservado para el final de la auditoría.


## 46. Primera extracción de JavaScript inline del frontend

### Cambios aplicados en la rama

Se retiraron bloques JavaScript inline que no necesitaban permanecer en el HTML:

- Portada: configuración de los enlaces comerciales de WhatsApp trasladada a `web/js/landing.js`.
- Panel: lectura inicial de la preferencia de tema trasladada a `web/js/tema-panel.js`, ejecutada desde el `head` para conservar la aplicación temprana del tema y evitar el destello visual.
- Panel: registro del service worker trasladado a `web/js/registrar-sw.js`.
- Google Identity Services: se eliminó el atributo inline `onload`; la inicialización se realiza desde `web/js/google-init.js` al evento `load`, cuando el script asíncrono de Google ya debe haber terminado de cargar.

Los archivos externos se sirven desde el mismo origen. No se modificó la lógica de autenticación, la configuración de Google ni el comportamiento funcional esperado de los enlaces y del service worker.

### Verificación estática

- `index.html`: ya no contiene bloques `<script>` inline.
- `panel.html`: ya no contiene bloques `<script>` inline ni el atributo `onload` de Google.
- La portada conserva el número de WhatsApp y el texto configurados; no se cambió el destino comercial.
- El workflow existente ejecuta `node --check` sobre todos los archivos `web/js/*.js` y `web/sw.js`; la ejecución CI asociada a estos cambios debe confirmar sintaxis.

### Trabajo todavía pendiente

Este estado corresponde al momento de la extracción inicial y quedó superado por las secciones posteriores: los atributos de evento y estilos inline de las cinco páginas HTML principales se retiraron y se cubrieron con pruebas.

No se activó CSP, no se cambió HSTS, no se modificó `web/_headers` y no se tocó configuración de Cloudflare o Render. La migración de manejadores del panel, superadmin y reserva pública se completó en secciones posteriores. Los bloqueadores actuales de CSP se describen en la sección 45 actualizada y en las secciones 50–53. El bloque de respaldos y recuperación continúa reservado para el final.


### Recuento ampliado de manejadores inline (revisión estática)

Se hizo una segunda pasada sobre los HTML y seis módulos JavaScript de interacción para no limitar el inventario a atributos escritos directamente en HTML.

En los HTML de la rama, la búsqueda de atributos de evento entre comillas encontró 71 en `web/panel.html`, 23 en `web/admin.html` y 9 en `web/cita.html` (103 en total). La cifra anterior del inventario para el panel era 72; queda registrada la discrepancia de una ocurrencia y no se debe tratar el recuento como una medición definitiva hasta normalizarlo con un parser HTML.

Además, los módulos inspeccionados generan controles con atributos `on*` dentro de plantillas HTML: `web/js/admin.js` (4), `web/js/cita.js` (7), `web/js/agenda.js` (13), `web/js/agendar.js` (2) y `web/js/servicios.js` (7). Son al menos 33 ocurrencias adicionales en esos cinco archivos; no se suman como controles únicos porque algunas plantillas pueden ejecutarse varias veces. La búsqueda fue parcial, no un barrido exhaustivo de todos los módulos.

La extracción no debe limitarse a reemplazar texto: para plantillas dinámicas hay que introducir delegación de eventos con atributos `data-action` y parámetros `data-*`, cuidando la codificación de valores y la compatibilidad de los flujos. No usar `eval`, `new Function` ni construir código ejecutable desde datos.

La pasada confirma que retirar los bloques `<script>` inline fue solo el primer paso. Las migraciones posteriores por pantalla se registran en las secciones 47–49; CSP continúa sin activarse por los bloqueadores de dependencias, estilos dinámicos y reportes.


### Primera migración funcional de eventos inline

Se retiraron los 9 manejadores inline estáticos de `web/cita.html` y los 7 manejadores `onclick` generados por plantillas en `web/js/cita.js`. Las acciones se conectan ahora mediante `web/js/cita-eventos.js`, delegación de eventos y un registro explícito de acciones con parámetros `data-*`. No se evalúan nombres de funciones ni código suministrado por el DOM.

La cobertura de regresión se amplió en `tests/test_frontend_security.py` para comprobar la ausencia de manejadores inline en esos dos archivos y la presencia de las acciones delegadas. La mención de CI en ejecución es histórica; las iteraciones posteriores terminaron con CI exitosa, según las secciones 47 y 53.

Una pasada estática ampliada de los módulos JavaScript encontró más plantillas con manejadores inline en `admin-catalogo.js`, `admin.js`, `agenda.js`, `agendar.js`, `auth.js`, `bloqueos.js`, `horarios.js`, `prestadores.js`, `recordatorios.js`, `servicios.js` y `telefonos.js`. También hay asignaciones de propiedades de evento como `img.onload`, `img.onerror`, `form.onsubmit` y `slug.oninput`; estas no son atributos HTML, pero deberán revisarse por separado para decidir si requieren migración.

La búsqueda cubrió los 29 archivos JavaScript listados en `web/js`, pero es una búsqueda estática de patrones y no sustituye una auditoría de ejecución ni una inspección exhaustiva de todos los HTML. No se activa CSP todavía.


## 47. Delegación de eventos dinámicos del panel

### Cambios aplicados en la rama

Se retiraron los manejadores de evento generados por plantillas en los módulos del panel:

- `agenda.js`: onboarding, tira de días, acciones de citas, menú «Más» y citas afectadas.
- `bloqueos.js`, `horarios.js`, `prestadores.js`, `recordatorios.js`, `servicios.js` y `telefonos.js`: acciones de sus listas y formularios.
- `auth.js`: el botón de reintento ya no recibe una cadena de código; ahora recibe una clave de lista y el despachador ejecuta únicamente funciones permitidas.

Las acciones se conectan mediante `data-panel-action`, `data-panel-change` y `data-*` validados en `web/js/panel-eventos.js`. La selección de día en la cita manual conserva su delegación específica en `agendar.js`. No se usa `eval`, `new Function` ni se ejecutan nombres de función provenientes del DOM.

### Verificación estática y pruebas

- Los ocho módulos del panel revisados no contienen ya atributos `onclick`, `onchange`, `oninput` u `onsubmit` en las plantillas.
- Las 29 claves `data-panel-action` encontradas en esos módulos tienen un caso explícito en el despachador.
- `horario-turno` usa un listener `change` con validación de clave, índice y campo.
- `htmlEstadoError` utiliza una lista de destinos permitidos para reintentar; no interpola código ejecutable.
- Se agregaron pruebas a `tests/test_frontend_security.py` para comprobar ausencia de atributos inline y correspondencia entre acciones y despachador.

La CI `51096403632` terminó con conclusión `success` para esta tanda: instalación de dependencias correcta, sintaxis de todos los JavaScript correcta, esquema MySQL cargado y `pytest tests/ -q` con **190 passed, 2 warnings**. La nueva cobertura de delegación y estilos inline quedó incluida en esa ejecución.

### Límites y siguientes pasos

La inspección estática de los módulos no detectó manejadores HTML inline en los archivos migrados. `apariencia.js` conserva `img.onload` e `img.onerror` asignados desde JavaScript; son propiedades de eventos, no atributos HTML y no requieren `unsafe-inline` en CSP. Se deben mantener las pruebas funcionales de agenda, horarios, servicios, prestadores, bloqueos, recordatorios, teléfonos y cita manual.

Las dependencias externas, la excepción temporal de estilos dinámicos y la falta de un receptor/procedimiento de informes CSP siguen impidiendo activar una CSP estricta. No se modificó `web/_headers`, Cloudflare, Render, Aiven ni `main`. Respaldos y recuperación permanecen reservados para el último bloque.



## 48. Extracción de estilos inline del frontend

Se extrajeron los dos bloques style que quedaban en las páginas HTML auditadas:

- El estilo de la portada pasó a web/css/landing.css; el único atributo style de la portada se sustituyó por la clase .preguntas-titulo.
- El estilo del aviso de privacidad pasó a web/css/privacidad.css.
- index.html y privacidad.html ahora enlazan sus hojas CSS del mismo origen.

La revisión de index.html, privacidad.html, panel.html, admin.html y cita.html encontró cero bloques style, cero atributos style, cero bloques script inline y cero atributos de evento HTML. Se agregó una prueba automatizada que protege la ausencia de estilos inline y comprueba los enlaces a las nuevas hojas CSS.

La extracción conserva los estilos y reglas visuales existentes; no cambia la lógica de negocio. La prueba nueva quedó incluida en la CI `51096403632`, que terminó con conclusión `success`: sintaxis JavaScript y esquema MySQL correctos; `pytest tests/ -q`: **190 passed, 2 warnings**.

### Estado CSP

Las páginas HTML auditadas ya no necesitan unsafe-inline en style-src por sus bloques o atributos de estilo. Esto no significa que CSP esté lista: todavía se debe revisar la totalidad de los recursos externos, imágenes, fuentes, conexiones, frames, worker y recursos dinámicos; y validar el comportamiento real con Google, PWA, panel, reserva y API. No se cambió web/_headers, Cloudflare, Render ni ninguna cabecera de producción.


## 49. Segunda pasada global de eventos y orígenes externos

Se volvió a revisar el conjunto de 29 módulos JavaScript de web/js. La búsqueda estática de atributos on* en plantillas y asignaciones .onclick/.onchange/.oninput/.onsubmit no encontró coincidencias en los módulos inspeccionados. En apariencia.js permanecen img.onload e img.onerror asignados mediante JavaScript; no son atributos de evento HTML ni necesitan unsafe-inline. Esta revisión de patrones no sustituye pruebas reales de navegador.

En las cinco páginas HTML principales se identificaron estos hosts externos: Google Fonts (fonts.googleapis.com y fonts.gstatic.com), jsDelivr (cdn.jsdelivr.net), Google Identity Services (accounts.google.com) y cdnjs (cdnjs.cloudflare.com). Los recursos de CSS revisados no contienen url() externas. La API de producción usa agenda-ya-api-epsh.onrender.com; el tratamiento de imágenes dinámicas también requiere considerar el origen de la API y blob: para previsualizaciones locales.

No se debe permitir cada host en todas las directivas: se debe asignar por tipo de recurso. La política candidata necesita revisar script-src, style-src, font-src, connect-src, img-src, frame-src, worker-src y manifest-src. CSP report-only sigue pendiente de un destino de reporte verificable y de una prueba de extremo a extremo de Google, PWA, panel, cita y API. No se activó CSP/HSTS ni se modificó infraestructura.


## 50. Matriz CSP candidata y deuda de estilos dinámicos

### Inventario de recursos por directiva

La siguiente matriz es una propuesta de trabajo, no una política aplicada. Se basa en las referencias encontradas en las cinco páginas HTML, los 31 módulos JavaScript, las cuatro hojas CSS, el manifiesto y el service worker.

| Directiva | Orígenes/capacidades observados | Decisión provisional |
|---|---|---|
| default-src | Recursos propios del sitio | 'self' |
| script-src | JS local; Google Identity Services; Coloris UMD en jsDelivr; QRCode.js en cdnjs | 'self' + https://accounts.google.com + https://cdn.jsdelivr.net + https://cdnjs.cloudflare.com. No se observó necesidad de unsafe-inline ni unsafe-eval. |
| style-src | CSS local; Bootstrap, Bootstrap Icons y Coloris en jsDelivr; Google Fonts CSS | 'self' + https://cdn.jsdelivr.net + https://fonts.googleapis.com. No se observó necesidad de bloques inline tras extraer landing y privacidad. |
| style-src-attr | Coloris, muestras de color y variables CSS de apariencia se manipulan mediante propiedades style/CSSOM | unsafe-inline sigue siendo una excepción temporal para atributos de estilo; eliminarla requiere rediseñar Coloris y el tema dinámico. |
| font-src | Google Fonts y fuentes de Bootstrap Icons | 'self' + https://fonts.gstatic.com + https://cdn.jsdelivr.net. |
| img-src | Imágenes locales, imágenes de API y previsualizaciones blob: | Candidata: 'self' + https://agenda-ya-api-epsh.onrender.com + blob:. El frontend y la vista previa Open Graph ya validan origen, protocolo y ruta exactos para logo/portada. Falta prueba real en navegador/preview. |
| connect-src | fetch de la aplicación a la API Render; Google Identity Services puede requerir su origen | 'self' + https://agenda-ya-api-epsh.onrender.com + https://accounts.google.com, sujeto a prueba real de Google. |
| frame-src | iframe de vista previa local y flujo de Google Identity Services | 'self' + https://accounts.google.com; validar el origen exacto del iframe GIS en navegador. |
| worker-src | Service worker local sw.js | 'self'. |
| manifest-src | manifest.webmanifest local | 'self'. |
| object-src | No se identificó contenido Flash/plugin | 'none'. |
| base-uri | No se identificó uso de base href | 'self'. |
| form-action | Formularios de autenticación/registro procesados por la aplicación | 'self', sujeto a prueba de Google GIS. |
| frame-ancestors | El frontend no debe ser embebido por sitios externos | 'self' si se mantiene la vista previa local; revisar coexistencia con X-Frame-Options SAMEORIGIN. |

### Navegación externa que no equivale a connect-src

WhatsApp (`wa.me`), Google Maps, Instagram y enlaces de navegación del navegador aparecen como destinos de enlaces. No deben añadirse automáticamente a `connect-src`; son navegaciones iniciadas por el usuario. Los enlaces se deben conservar con `rel=noopener` cuando abren otra pestaña.

### Cambios recientes que reducen la superficie

- Los modales del panel y superadmin ahora abren/cierran con la clase `abierto`, no escribiendo `element.style.display`.
- La comprobación de modal abierto usa `classList.contains`.
- El error de disponibilidad ya no genera `style="grid-column:..."`; usa la clase `.error-horas` en `web/css/cita.css`.
- Se añadieron pruebas que impiden volver a generar atributos `style` en plantillas JS y que verifican el comportamiento de modales por clases.

Persisten asignaciones de estilo para las variables CSS de la apariencia por negocio y las muestras de color; además Coloris administra estilos de controles. Por eso `style-src-attr 'unsafe-inline'` es todavía una excepción temporal de la matriz candidata, no una autorización para scripts inline.

### Bloqueadores antes de desplegar CSP

1. **Completado en código:** `cita.js` y la Function Open Graph aceptan solo el origen/protocolo de API_URL y rutas públicas de imagen logo/portada. Cubierto por pruebas Node y CI; falta validación manual en navegador/preview y revisar si existen registros históricos externos.
2. Probar el flujo Google Identity Services en navegador y registrar los orígenes reales de scripts, frames y conexiones.
3. Probar imágenes subidas, cambio de apariencia, previsualización, iconos, fuentes y QR en navegador móvil y escritorio.
4. Definir un receptor CSP verificable antes de usar `Content-Security-Policy-Report-Only`; no se ha creado endpoint. Debe tener límites de tamaño/frecuencia, validación de Content-Type y esquema, retención mínima, redacción de URLs/datos y protección contra abuso. No debe guardar reportes crudos en la BD transaccional de Aiven.
5. Activar primero Report-Only en un entorno de prueba, revisar reportes, corregir violaciones y solo después pasar a enforcement.
6. Evaluar SRI para los recursos CDN versionados y confirmar que las versiones y hashes coincidan antes de añadir integrity.

No se cambió `web/_headers`, CSP/HSTS, Cloudflare, Render, Aiven ni `main`. La matriz no debe copiarse a producción como política final sin completar estos bloqueadores.


### Aplicación por ruta: reducir excepciones

La política final debería ser específica por página, no una excepción global:

- `/` y `/privacidad`: sin estilos inline ni `style-src-attr 'unsafe-inline'`; sus hojas CSS son locales y la portada carga Google Fonts.
- `/admin`: sin `style-src-attr 'unsafe-inline'` una vez comprobado que el catálogo y horarios de superadmin no generan estilos inline; los modales ya usan clases.
- `/negocio`: requiere todavía evaluar `style-src-attr` por Coloris y los controles de color.
- `/<slug>` y `cita.html`: requieren todavía evaluar `style-src-attr` por las variables CSS de apariencia dinámica que aplica `cita.js`.

Aunque `_headers` admite patrones de ruta para assets estáticos, no aplica a respuestas generadas por Pages Functions. Las rutas `/negocio`, `/negocio/slug` y `/<slug>` requieren cabeceras añadidas desde sus Functions; no se cambia `_headers` en esta etapa.


## 51. Punto de aplicación de cabeceras CSP en Cloudflare Pages Functions

### Hallazgo de plataforma confirmado

La documentación oficial de Cloudflare Pages indica que el archivo `_headers` solo aplica a respuestas de assets estáticos; no aplica a respuestas generadas por Pages Functions, incluso si la URL coincide con una regla. Las Functions deben adjuntar las cabeceras directamente a la respuesta que devuelven.

Esto afecta rutas centrales de Agenda Ya:

- `functions/[slug].js` genera la página pública `/slug` mediante `env.ASSETS.fetch`, y luego la transforma con `HTMLRewriter`.
- `functions/negocio/[[slug]].js` genera `/negocio` y `/negocio/slug` mediante `env.ASSETS.fetch` y `HTMLRewriter`; también genera el manifiesto personalizado.
- `web/_headers` sí cubre las respuestas de assets estáticos que sirve Pages, pero no debe considerarse suficiente para las páginas HTML transformadas por esas Functions.

### Consecuencia de arquitectura

La implementación debe centralizar la política de cabeceras en un helper reutilizable para Pages Functions. El helper `functions/_security-headers.js` ya está implementado y probado: clona la respuesta transformada y preserva status, statusText y body sin consumir el stream. Solo se añadirá `Content-Security-Policy-Report-Only` cuando exista un receptor de reportes real y probado. El manifiesto JSON no necesita la misma política HTML.

En paralelo, `web/_headers` podrá aplicar la política apropiada a los HTML estáticos (`/`, `/admin`, `/panel` o `/cita`, según la resolución final de assets) y a recursos estáticos cuando corresponda. Se deben probar las cabeceras reales de cada URL con `curl` o DevTools, incluyendo rutas limpias y assets, para evitar creer que una regla cubre una Function cuando no lo hace.

### Estado

Hallazgo documentado. El helper `functions/_security-headers.js` ya está implementado en la rama y lo invocan ambas Functions HTML; no se modificaron `web/_headers` ni la configuración de Cloudflare. La fuente oficial consultada es Cloudflare Pages Docs, “Headers”, actualizada el 16-dic-2026: https://developers.cloudflare.com/pages/configuration/headers/.


## 52. Validación de cambios de estilo y modales para CSP

Se eliminaron los últimos usos de `element.style.display` en la apertura/cierre de modales de panel y superadmin; el estado visual ahora usa `.modal-fondo.abierto`. La agenda detecta el estado con `classList.contains`. El mensaje de error de disponibilidad dejó de emitir el atributo `style` desde una plantilla JavaScript y usa `.error-horas` en la hoja CSS.

Se amplió `tests/test_frontend_security.py` para impedir atributos `style` generados por cualquier módulo JS, comprobar que las páginas HTML no contengan bloques `<script>` inline y validar que los modales usen clases CSS. CI `51098571965` terminó `success`: **192 passed, 2 warnings**, sintaxis JavaScript y esquema MySQL correctos. El commit validado fue `a5c5b7149d72b83fee3f62c42abf4ebd78c189fb`; después solo se añadieron notas documentales sobre CSP/Cloudflare. Persisten estilos dinámicos de apariencia y Coloris, que explican la excepción temporal de `style-src-attr` en la matriz candidata.



## 53. Revisión de respuestas HTML de Pages Functions e imágenes públicas

### Comportamiento de las dos Functions

Se inspeccionaron completas las Functions actuales:

- `functions/[slug].js`: devuelve el asset de `/cita`; para navegadores de enlaces sociales además consulta la ficha pública y transforma el HTML con `HTMLRewriter`. Los redirects de slug con diagonal final se devuelven antes de obtener el HTML.
- `functions/negocio/[[slug]].js`: sirve el asset `/panel`, agrega `<base href="/">` y transforma el HTML. La ruta especial del manifiesto devuelve JSON; las rutas con diagonal final devuelven redirect.

No existe `functions/_middleware.js` ni `functions/_routes.json` en la rama revisada. Por tanto, no hay hoy middleware global propio que añada cabeceras. Un middleware global no es necesario para cubrir estas dos respuestas HTML y podría ampliar el conjunto de solicitudes que pasan por código de Function; conviene evitar esa complejidad hasta comprobar el enrutamiento y el costo real.

### Diseño recomendado para el siguiente cambio

La opción más acotada se implementó en la rama con `functions/_security-headers.js`, importado por ambas Functions. El helper se invoca después de la transformación HTML; en la Function pública también se invoca en la ruta de navegador normal, sin `HTMLRewriter`. El helper debe:

1. Comprobar que la respuesta sea HTML mediante `Content-Type`; no imponer CSP HTML al manifiesto JSON.
2. Crear una nueva `Response` con el body original y las propiedades de la respuesta, sin leer ni consumir el stream.
3. Añadir únicamente las cabeceras base ya acordadas y, cuando exista un receptor real, la política CSP en modo Report-Only.
4. No alterar status, statusText, Location, Cache-Control, ETag ni otras cabeceras funcionales.
5. Mantener los redirects y respuestas no HTML fuera de la transformación CSP, salvo que se decida explícitamente una política base separada para ellos.

Se necesitan pruebas unitarias con respuestas HTML, JSON, redirect, body stream y cabeceras preexistentes; además, pruebas de integración en un preview de Pages que verifiquen la respuesta HTTP real de `/slug` y `/negocio/slug`. El helper ya añade `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: SAMEORIGIN` y `Permissions-Policy: camera=(), microphone=(), geolocation=()` exclusivamente cuando `Content-Type` es `text/html`. Clona la respuesta conservando body, status, statusText y cabeceras. El manifiesto JSON y los redirects no pasan por el helper. Se añadieron pruebas estáticas y la CI amplió la comprobación de sintaxis Node a los módulos de Pages Functions. La ejecución CI de estos cambios todavía debe consultarse antes de declarar validación.

### Revisión del origen de logos y portadas

El backend no permite que el dueño envíe una URL arbitraria al guardar apariencia: `PUT /panel/apariencia` no incluye logo ni portada en el modelo editable. `PUT /panel/imagen/{tipo}` almacena el archivo validado en la tabla `imagenes` y guarda en `negocios.logo_url/portada_url` una ruta relativa propia con versión, del tipo `/publico/{slug}/imagen/{tipo}?v=...`.

El frontend público `_urlImagen()` y la Function de vista previa social ya normalizan las URLs con `URL` y solo aceptan el origen exacto de `API_URL`, el protocolo configurado y las rutas `/publico/{slug}/imagen/(logo|portada)`. Rechazan host externo, protocolo distinto, credenciales, fragmentos, rutas ajenas y valores malformados. La vista previa Open Graph usa el icono propio del sitio como fallback si no hay una imagen permitida.

Esta decisión se apoya en el flujo de escritura observado: el dueño no puede guardar URL arbitraria desde `PUT /panel/apariencia`; `PUT /panel/imagen/{tipo}` procesa y almacena archivos validados y escribe rutas relativas propias. No se inspeccionó la base de producción, por lo que no se puede garantizar que no existan registros históricos introducidos manualmente. Si alguno usaba un host externo, ahora dejará de mostrarse; el dato no se modifica ni elimina.

Se añadieron pruebas Node ejecutables que verifican rutas relativas y absolutas válidas del API, rechazo de host externo/protocolo incorrecto/credenciales/rutas no permitidas, validación Open Graph, conservación de status/body/headers al proteger HTML y no intervención sobre JSON o redirects. `.github/workflows/pruebas.yml` ejecuta `node --test tests/test_image_url_validation.mjs`. CI `51103866516` terminó `success`: sintaxis JavaScript correcta, cuatro pruebas Node correctas y `194 passed, 2 warnings` en pytest.

Para la futura CSP de producción, la directiva de imágenes puede limitarse al origen de la API `https://agenda-ya-api-epsh.onrender.com`, además de `'self'` y `blob:` para previsualizaciones locales del panel. No activar la política hasta probar la carga real de imágenes, GIS, QR, fuentes y los informes CSP.

### Estado

La CI de cabeceras base corregida terminó `success` (run `51102386322`). La normalización de imágenes y el helper de cabeceras se encuentran validados por CI, pero no se han desplegado ni probado en navegador/preview. No se modificó `web/_headers`, Cloudflare, Render, Aiven ni `main`.


## 54. Receptor de informes CSP: requisitos y decisión de seguridad

### Decisión actual

No se crea todavía un endpoint de informes ni se activa `Content-Security-Policy-Report-Only`. Un receptor anónimo es una superficie pública: cualquier visitante podría enviar cuerpos grandes, informes falsos o volúmenes elevados. Además, los navegadores pueden incluir URLs completas, rutas con identificadores y parámetros que no deben terminar indiscriminadamente en logs o en la base transaccional.

### Requisitos mínimos antes de implementarlo

1. Aceptar solo los formatos de reporte que realmente se vayan a emitir (`application/csp-report` para el formato heredado y/o `application/reports+json` para Reporting API); rechazar tipos desconocidos.
2. Limitar el cuerpo por bytes antes de parsearlo, rechazar JSON malformado y limitar cantidad/profundidad de entradas.
3. Aplicar rate limiting en el borde y una segunda protección en el receptor. No confiar en una limitación en memoria de un solo proceso.
4. No guardar cuerpos crudos. Extraer únicamente campos útiles, truncar valores y eliminar query strings, fragmentos, identificadores de cita, teléfonos y cualquier dato personal antes de registrar.
5. Definir retención corta, acceso restringido y procedimiento de borrado; los reportes no deben almacenarse en tablas de negocio ni en la BD Aiven compartida.
6. Responder rápido con un código sin contenido y no realizar consultas a MySQL ni operaciones de negocio.
7. Probar límites, payloads malformados, floods y comportamiento ante caída del receptor antes de publicar el URI en una cabecera.

### Alternativas que deben evaluarse

- Servicio de recolección de reportes con controles de privacidad, retención y límites verificables.
- Worker/servicio separado con rate limiting del proveedor y almacenamiento efímero o agregado.
- En entorno de prueba, inspección de violaciones mediante DevTools puede servir para validar la política, pero no sustituye un receptor si se desea recopilar reportes de usuarios reales.

### Estado

Requisitos documentados; no se creó endpoint, Worker, tabla, almacenamiento ni regla de Cloudflare. No se activó Report-Only ni enforcement. La próxima tarea técnica segura es inventariar SRI de CDN y preparar un plan de prueba de navegador/preview; la selección del receptor queda bloqueada hasta contar con un destino y una política de retención aprobados.



## 55. Inventario SRI de dependencias externas

### Recursos versionados aptos para evaluar Subresource Integrity

El HTML actual carga dependencias versionadas desde CDN y todavía no declara atributos `integrity` ni `crossorigin`:

| Recurso | Uso | Página(s) | Decisión |
|---|---|---|---|
| Bootstrap CSS 5.3.0 | Estilos del panel y superadmin | `web/panel.html`, `web/admin.html` | Candidato SRI |
| Bootstrap Icons 1.11.3 CSS | Iconografía | Panel, superadmin y cita pública | Candidato SRI |
| Coloris CSS 0.25.0 | Selector de color | Panel | Candidato SRI |
| Coloris UMD 0.25.0 | Selector de color | Panel | Candidato SRI |
| QRCode.js 1.0.0 | Generación QR | Panel | Candidato SRI |

### Recursos que requieren tratamiento distinto

- Google Identity Services (`accounts.google.com/gsi/client`) es un recurso de proveedor que puede evolucionar; no se fija un hash sin política de versionado y compatibilidad documentada por Google.
- Google Fonts usa una URL CSS que puede variar por negociación de navegador y contenido servido por Google; SRI directo sobre esa hoja no es una solución estable. Puede evaluarse autoalojar fuentes si se acepta mantenerlas y actualizar licencias/archivos.
- Los scripts y estilos propios del sitio no necesitan SRI mientras se sirven desde el mismo origen y están bajo el control del despliegue.

### Procedimiento seguro

No se añadieron hashes inventados ni se calculó SRI sobre contenido no descargado/verificado. Antes de editar HTML:
1. Descargar cada recurso exacto de la versión declarada desde el CDN que usa la página.
2. Calcular SHA-384 sobre los bytes exactos y verificar que el CDN entregue el mismo contenido para cada URL.
3. Confirmar que las respuestas CORS permiten SRI cross-origin y añadir `crossorigin="anonymous"` junto a `integrity`.
4. Ejecutar pruebas de carga real en preview y verificar que no haya bloqueos, redirecciones inesperadas ni cambios silenciosos de contenido.
5. Automatizar en CI la comprobación de que URL, versión y hash no se desincronicen; actualizar el hash únicamente junto con una actualización deliberada de dependencia.

### Estado

Inventario estático completado. No se añadieron atributos SRI ni se cambiaron URLs CDN, dependencias o páginas. Google GIS y Google Fonts quedan fuera del primer lote. La incorporación de SRI queda pendiente de obtener y verificar los bytes reales y probar preview.


## 56. Revisión puntual de escrituras CSSOM dinámicas

Se revisaron de nuevo los módulos que participan en apariencia y reserva pública. El inventario actual confirma dos usos deliberados de estilos dinámicos desde JavaScript:

- `web/js/apariencia.js::_pintarMuestrasColor()` asigna `backgroundColor` y `color` a los dos campos de muestra para reflejar el color elegido por el dueño.
- `web/js/cita.js::aplicarApariencia()` escribe propiedades CSS personalizadas `--principal`, `--fondo`, `--texto`, `--boton-texto` y `--rojo` en `document.documentElement.style`, además de `colorScheme`. Esas propiedades permiten que la página pública adopte los colores personalizados del negocio y mantenga contraste.

No son atributos HTML escritos en el markup ni manejadores inline, pero sí mutaciones CSSOM que deben probarse con la política CSP real del navegador. No se reemplazaron por clases estáticas porque los colores son valores configurables por cada negocio y una clase finita no representaría todos los valores válidos.

### Consecuencia para CSP

La excepción temporal de `style-src-attr 'unsafe-inline'` no debe atribuirse únicamente a Coloris: también cubre las muestras de color y la aplicación de variables CSS de la página pública. Antes de intentar eliminarla hay que comprobar el comportamiento real de CSSOM bajo CSP en los navegadores objetivo y diseñar una alternativa que preserve colores personalizados. No se amplía `style-src` con `unsafe-inline` y no se habilita CSP todavía.

### Alcance de la revisión

Se verificaron además `servicios.js`, `tema-panel.js`, `agendar.js`, `panel-eventos.js`, `admin-eventos.js` y `registro.js`; no se encontraron otras escrituras `.style`, `cssText` o `setAttribute("style", ...)` en esos módulos. Esta comprobación puntual no sustituye una prueba dinámica en navegador.


## 57. Registro autónomo: aceptación del aviso y trazabilidad

### Hallazgo

Se revisaron conjuntamente el formulario generado en `web/js/registro.js` y el endpoint `POST /auth/google/registro` de `routers/registro.py`.

- El formulario crea un checkbox `required` que indica aceptación de las condiciones y del aviso de privacidad, pero no le asigna atributo `name`. Por ello, `new FormData(f)` no incluye ese control en el JSON enviado.
- El modelo Pydantic `Registro` tampoco define un campo de aceptación/versión del aviso y el endpoint no registra evidencia de consentimiento.
- La obligatoriedad actual es una validación del navegador, no una validación equivalente del servidor; un cliente HTTP puede invocar directamente el endpoint sin ese checkbox.
- El campo trampa `web` sí se envía y se valida en el servidor, pero no sustituye la evidencia de aceptación.

### Riesgo y decisión

El flujo no permite demostrar desde los registros de alta qué versión del aviso aceptó el titular ni cuándo lo hizo. No se debe presentar el checkbox visual como constancia persistida. El aviso de privacidad completo también sigue pendiente de publicación según el estado de producto reportado.

No se cambió el endpoint ni el esquema de base de datos en esta pasada. La corrección requiere decidir primero el texto legal final y su versión, y después definir qué evidencia mínima se conservará (por ejemplo, versión del aviso y fecha/hora del servidor). No almacenar datos adicionales innecesarios ni introducir una migración hasta justificar el modelo y su retención. La validación del servidor deberá rechazar ausencia de aceptación y el frontend deberá enviar el campo explícitamente.

### Estado de la revisión

Hallazgo confirmado por lectura estática de ambos extremos. No se ejecutó un alta de prueba en navegador ni se alteró producción. Es un pendiente funcional/legal para resolver antes de abrir el registro autónomo al público general; no bloquea el uso interno de las cuentas ya creadas. La auditoría continúa.


## 58. Destino seguro al abrir notificaciones push

### Hallazgo y corrección

El service worker recibía `event.notification.data.url` y lo pasaba directamente a `new URL(..., self.location.origin)`. Esa resolución acepta URLs absolutas de otros orígenes; aunque el backend actual genera únicamente `/negocio`, el consumidor no imponía esa garantía.

Se añadió `destinoNotificacion()` en `web/sw.js`: solo permite rutas del mismo origen con forma `/negocio` o `/negocio/{slug}`, rechaza otros orígenes/esquemas/rutas y usa `/negocio` como fallback. Devuelve solo el pathname, por lo que no conserva query ni fragmento del payload. El clic de la notificación construye la URL final a partir de ese resultado.

### Pruebas y límites

Se añadió `tests/test_service_worker.mjs` para probar rutas válidas, orígenes externos, esquemas peligrosos y rutas fuera del panel. La CI ahora ejecuta esa prueba además de la validación de sintaxis JavaScript. La prueba cubre la función pura de normalización; no simula el ciclo real de notificaciones de Chrome/Safari ni sustituye la prueba en dispositivos.

Estado: cambio en la rama `evolucion-profesional-agenda-ya`; los runs `51107577743` (código) y `51107619227` (documentación) terminaron en `success`. No se modificó el esquema de datos ni producción. Sigue pendiente la prueba manual de instalación y notificaciones en Android/iPhone.


## 59. Propiedad de las suscripciones push al desactivar un dispositivo

### Hallazgo

El endpoint autenticado `POST /panel/push/desuscribir` eliminaba una suscripción por `endpoint` y `negocio_id`, sin incluir `usuario_id` en el filtro. La tabla ya asocia cada endpoint a un usuario y la operación de alta impide transferirlo a otro usuario. Por tanto, un dueño del mismo negocio que conociera el endpoint de otro dueño podía eliminar la suscripción ajena.

### Corrección

La eliminación ahora exige coincidencia simultánea de endpoint, negocio y usuario autenticado. La operación sigue respondiendo correctamente cuando no encuentra filas, para que el cliente pueda repetir la desactivación sin revelar si existe una suscripción ajena. No requiere migración ni cambia el envío de avisos a los dispositivos restantes.

Se añadió una prueba de regresión con dos usuarios dueños del mismo negocio: el segundo intenta desactivar el endpoint del primero y la prueba comprueba que la fila original permanece asociada al propietario correcto.

### Alcance y validación

Cambio aplicado únicamente en `routers/panel.py` y `tests/test_push.py`, en la rama de auditoría. CI `51108153341` terminó `success`: validación JavaScript, pruebas Node, carga del esquema MySQL y `pytest` completados. No se tocó Aiven, Render, Cloudflare ni `main`. La prueba automatizada no sustituye la comprobación manual del ciclo activar/desactivar/cerrar sesión en navegadores reales.


## 60. Revocación local de notificaciones al cerrar sesión

### Hallazgo

La rutina de cierre de sesión intentaba borrar la suscripción push remota con el JWT actual, pero conservaba la suscripción del navegador. Si la petición fallaba por falta de red, expiración/revocación del JWT o indisponibilidad de la API, el endpoint podía seguir activo en el navegador y continuar recibiendo avisos de la cuenta anterior. En un dispositivo compartido, esto podía exponer notificaciones a la siguiente persona que utilizara el navegador.

### Corrección

`quitarAvisosDeEsteDispositivo` ahora obtiene la suscripción y ejecuta primero `PushSubscription.unsubscribe()` localmente. Después intenta eliminar la fila remota con el JWT disponible y `keepalive`. La baja remota sigue siendo secundaria: un error de red o un token ausente no impide revocar el endpoint local. La operación de desactivar avisos desde el menú conserva su flujo autenticado normal.

Se añadió `tests/test_push_logout.mjs` para comprobar: token ausente, fallo de red, orden de revocación local antes de la petición remota, y navegador sin soporte push. CI ejecuta esta prueba.

### Límites

La prueba usa un entorno simulado de navegador; no reemplaza la validación manual en Android/iOS y escritorio. Si la baja remota falla, la fila antigua puede permanecer en MySQL hasta que el proveedor push la marque como caducada (404/410) en un envío posterior; sin embargo, el endpoint ya fue revocado localmente y no debe recibir avisos en ese dispositivo.

Cambio en `evolucion-profesional-agenda-ya`; CI `51113046503` terminó `success`, incluyendo sintaxis JavaScript, pruebas Node, carga del esquema MySQL y `pytest tests/ -q`. La prueba automatizada no sustituye la validación manual en Android/iOS y escritorio. No requiere migración ni cambios en Aiven, Render o Cloudflare.


### Límites de entrada en cambio de contraseña

La revisión de los modelos de autenticación detectó que `password_actual` no tenía longitud máxima, aunque las contraseñas de login y las nuevas ya estaban limitadas a 72 caracteres. Se añadió un máximo de 72 también al campo actual y atributos `maxlength` a los tres campos del formulario del panel. La suite `tests/test_auth_input_validation.py` comprueba límites inferior/superior y valores válidos en el borde. No cambia hashes existentes, política de sesiones, migraciones ni configuración externa.


## Autenticación Google: disponibilidad del proveedor

La verificación de Google distingue ahora credenciales inválidas de una indisponibilidad de transporte/proveedor. Un token rechazado continúa respondiendo 401; los errores de transporte reconocidos por google-auth responden 503 con Retry-After: 5, sin exponer el mensaje interno del proveedor. La misma política se aplica al inicio de sesión y al alta autónoma. Se añadieron pruebas HTTP para ambos endpoints que simulan GoogleAuthError y comprueban estado, cabecera y mensaje público.

Este cambio evita presentar una caída temporal de Google como credencial incorrecta o como error 500 no controlado. No se reintenta automáticamente la verificación ni se crea una cuenta cuando Google no pudo validar la credencial.

**Pendientes del flujo de alta autónoma:** el checkbox de aviso de privacidad sigue siendo una validación exclusivamente de navegador y no se persiste evidencia/versión de aceptación en el servidor. La apertura pública del registro permanece bloqueada hasta que se publique el aviso definitivo, se decida qué evidencia conservar y se implemente su validación del lado servidor. No se inventó texto legal ni se agregó una migración sin esa decisión. La revisión de vinculación Google/correo y el registro autónomo continúa hasta completar la matriz de casos y las pruebas de concurrencia/duplicidad.


## Vinculación inicial de Google: protección ante carreras concurrentes

La vinculación por correo se realizaba mediante una lectura de usuario sin Google asociado seguida de un UPDATE por id. Aunque google_sub tiene índice único, este no evita que dos solicitudes con identidades distintas compitan por actualizar la misma fila; el segundo UPDATE podía reemplazar el primer identificador si ambas habían leído previamente la fila sin vínculo.

La actualización ahora es condicional: solo modifica la fila si google_sub IS NULL, el usuario sigue activo y conserva el rol de dueño. Si no modifica exactamente una fila, la solicitud vuelve a consultar por el sub que acaba de verificar; únicamente puede continuar si esa misma identidad es la que quedó asociada. Así una solicitud perdedora no recibe un JWT ni puede sustituir el vínculo.

Se agregó una prueba concurrente con dos credenciales verificadas para el mismo correo: exactamente una debe iniciar sesión (200), la otra debe ser rechazada (404), y la base debe conservar uno de los dos sub sin quedar sobrescrito por una segunda respuesta exitosa. La prueba usa el MySQL aislado de CI; no consulta ni modifica Aiven.

Alcance: esta corrección cubre la carrera de la primera vinculación por correo. No resuelve el pendiente de evidencia de aceptación del aviso de privacidad para el registro autónomo, ni sustituye las pruebas de proveedor Google real y navegador.
