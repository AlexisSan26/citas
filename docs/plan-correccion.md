# Plan de corrección de Agenda Ya

Auditoría v2 sobre `48be215`. Cada bloque parte de `main` actualizado en su propia rama.
«Corregido» indica un cambio probado en la rama. El bloque 1 está integrado en main (03de918). El bloque 2 se integró en main (9fa19f4). El bloque 3 se integró en ffad740. El bloque 4 se integró en 689e413. El bloque 5 se integró en 4f0fbb0. El bloque 6 se integró en 7ecb16b. El bloque 7 se integró en 2ca6d8e. El bloque 8 se integró en ccd97be. El bloque 9 parte de ccd97be y queda pendiente de integración.

| Bloque | ID | Estado | Evidencia o pendiente |
| --- | --- | --- | --- |
| 1 | A01 | Corregido | Prueba de respuesta tardía con dos citas y cambio de sesión en `test_reservas_catalogo.mjs` |
| 1 | A02 | Corregido | Vigencia, bloqueo de altas y cambios, consulta, descarga diaria y cancelación en `test_panel.py` y `navegador_api.py` (360 y 1440 px). |
| 1 | A13 | Corregido en la API | Rechazo 413 por cabecera y por bytes en ASGI, antes del análisis. Pruebas de fragmentos e imágenes en `test_imagenes.py`. |
| 1 | B12 | Corregido | Margen de título, texto y botones a 320, 360, 390 y 1440 px con texto al 100, 150 y 200 % en `navegador.py`. |
| 2 | M18 | Corregido | CI con MySQL 8.4, TLS verificado, fixture y migraciones. Prueba en test_ci.py. |
| 2 | A16 | Corregido | Arranque con mínimos de 018, aviso ante ampliaciones compatibles y verificación exacta en CLI y CI. Pruebas en test_esquema.py. |
| 2 | M19 | Corregido | Inventario generado de 001–018 y guías de instalación y actualización desde 014, verificadas en test_esquema.py. |
| 2 | M20 | Corregido | Instalación verificada con usuario restringido, destino explícito, cero negocios y cero usuarios. Demo separada. Ver test_esquema.py. |
| 2 | M21 | Corregido | Instalación con hashes en Linux y Windows. Colorama condicionado a win32. CI, Dependabot y caducidad probados en test_ci.py. |
| 2 | B08 | Evaluado, pendiente de parche | Aplicabilidad revisada el 26/12/2026. Logo, portada e iconos probados sin ImageMath. CVE-2026-137940 con excepción autorizada hasta el 09/01/2027 UTC o hasta que se informe una corrección. |
| 2 | A12 | Corregido | API común de Pages y navegador. test_dominios.mjs comprueba el bloqueo y las solicitudes a una API sintética. |
| 2 | M29 | Corregido | Arranque fuera de desarrollo con clave ausente, corta, compartida o independiente y reserva sin extras en test_arranque_produccion.py. |
| 3 | M03 | Corregido | Prueba de fecha y hora idénticas en ambos canales en test_bloque3.py. |
| 3 | M25 | Corregido | Migración 019. Pruebas de ayer, hoy con confirmación y mañana en test_bloque3.py. |
| 3 | M26 | Corregido | Bloqueo global y del negocio, consulta, cancelación y desbloqueo en test_bloque3.py. |
| 3 | M01 | Corregido | Prueba de retiro de servicio, variante y asignación, nuevas reservas y baja del profesional en test_bloque3.py. |
| 3 | M02 | Corregido | Dos pantallas de cliente y panel y dos editores de semana compiten en test_m02_dos_pantallas. La versión se verifica dentro de la transacción. |
| 3 | A11 | Corregido | Migración 020. Recuperación con la misma solicitud solo tras un 404 de consulta. Pruebas de corte antes y después del commit, recarga, doble toque y caducidad en test_bloque3.py, test_reservas_catalogo.mjs y navegador_api.py. |
| 3 | M24 | Corregido | Renombrar servicio raíz, variante o profesional con precio y duración idénticos invalida la cotización en ambos canales. Pruebas en test_bloque3.py. |
| 3 | B04 | Corregido | Prueba de 45, 90 y 120 minutos con extras, cambio del catálogo y fin a medianoche en test_bloque3.py. |
| 4 | A15 | Corregido | 021. Prueba de respuesta neutra, caducidad, un uso y revocación en test_bloque4.py. Entrega real pendiente de configurar Resend. |
| 4 | A10 | Corregido | 022. Alta voluntaria con confirmación, caducidad de prueba, rechazo de reutilización, respaldos y permisos en test_bloque4.py y navegador_api.py. Activar en cada cuenta. |
| 4 | M14 | Corregido | 023, contadores compartidos y pruebas de proxy y 429. Validar proxy real en bloque 9. |
| 4 | M31 | Corregido | Espera compartida, caducidad, identidad desconocida y acceso de otra cuenta en la misma red. |
| 4 | M13 | Corregido | JWT de 30 minutos, prueba de recarga y CSP en Chromium y Functions. |
| 4 | M32 | Corregido | Bootstrap e iconos con SHA-384, CORS y pruebas en Chromium. HSTS de 300 segundos en HTML y API HTTPS. Verificar TLS real antes de integrar. |
| 5 | A14 | Corregido | Prueba de Siteverify simulado, aislamiento, ventana móvil, intentos y navegador móvil. Activación pendiente de claves. |
| 5 | M08 | Corregido según decisión | Doble captura, destino visible y corrección probada con aislamiento y revocación. Verificación por código en bloque 9. |
| 5 | M11 | Corregido | Pruebas de registro fallido, aislamiento del dispositivo, aceptación y caducidad. Entrega física pendiente. |
| 5 | M12 | Riesgo aceptado | Se conserva el detalle en pantalla bloqueada. Anuncio y metadatos solo para barberías, con prueba en test_bloque5.py. |
| 5 | M07 | Corregido | Plazo de lectura, 401, 402, 429, 5xx y Retry-After. Pruebas de red y arranque en test_errores_acceso.mjs y navegador_api.py. |
| 6 | M04 | Corregido | Horarios con hora de consulta y reintento independiente. Fallo y recuperación en navegador.py. |
| 6 | M05 | Corregido | Medianoche de México, fecha manual, última lectura y menú Más con foco durante el refresco en navegador.py. |
| 6 | M10 | Corregido | Hoy +29 cliente y +60 dueño inclusive, inicios cada 30 min y al terminar una cita en :15 o :45 si cabe. Límites y reprogramación en test_citas_publico.py. |
| 6 | M27 | Corregido | Calendario por teclado y primeras acciones visibles en 320, 360, 390 y 1440 px, con uno y cinco profesionales, nombres largos y día vacío en navegador.py. |
| 6 | M06 | Corregido | Formularios con errores asociados, Tab, Mayús+Tab, Escape, retorno del foco y texto al 200 % en navegador.py. Pendiente validar con lector real. |
| 6 | B05 | Corregido | Contraste calculado de Recordatorios y Apariencia en claro y oscuro y horas de la portada en navegador.py. |
| 6 | B06 | Corregido | Imagen con alt vacío, QR oculto al lector y enlace accesible. Copia simulada en navegador.py y prueba en test_dominios.mjs. |
| 6 | B07 | Corregido | Etiquetas, una actualización por error de login, estado del administrador y jerarquía de títulos en navegador.py. Pendiente escucha con lector real. |
| 7 | A03 | Corregido | 024. Revisión explícita, ensayo opcional sin escritura y publicación en test_bloque7.py y navegador_api.py. |
| 7 | A05 | Corregido | 025. Cobros por meses, importes y fechas validados, referencia única y recibos internos en test_bloque7.py y test_admin.py. |
| 7 | A04 | Corregido | 026. Alta simultánea, reactivación, cambios de nivel y permanencia de lugares de fundador en test_bloque7.py. |
| 7 | M16 | Corregido | Avisos a 7, 3, 1 y 0 días y al vencer, cupo, precio y WhatsApp en test_bloque7.py y navegador_api.py. |
| 7 | M17 | Corregido | 027. Oferta condicionada a lugares, prueba, demo y primera reserva pública en test_bloque7.py y navegador_api.py. |
| 7 | B01 | Corregido | Directorio con 500 negocios, filtros y renovación. Pruebas en test_bloque7.py y navegador_api.py. |
| 8 | M28 | Corregido | Ruff, detect-secrets y axe-core sobre tres flujos a 360 y 1440 px. test_ci.py y navegador_api.py. |
| 8 | M15 | Corregido | carga_panel.py con 20, 100 y 500 paneles, test_calendario_panel.mjs. Cuota real pendiente de infraestructura. |
| 8 | M30 | Corregido | Reproducción con MySQL TLS, variable de sesión y candado en test_pool.py. Sin modificar el conector. |
| 8 | M09 | Corregido | Migración 028, 12 zonas, medianoche, avisos, cambios estacionales y confirmaciones en test_zonas.py, test_recordatorios_web.mjs y navegador_api.py. |
| 8 | B02 | Corregido | Meta robots y cabeceras de Pages Functions en test_dominios.mjs. Portada, enlace, QR y vista social disponibles. |
| 8 | B03 | Corregido | Mismos casos para formulario API, Pages y navegador en direcciones.json. Límites de fechas y extras y versión del aviso en test_registro.py. |
| 8 | B10 | Corregido | medir_panel.py y navegador.py. Dos scripts menos al abrir y 13 % menos bytes gzip en frío. Tiempo real pendiente. |
| 8 | B11 | Corregido | Ficha vigente, guía anterior archivada y contraste con auth.py y sesion.js en test_seguridad.py. |
| 9 | A08 | Preparado | test_respaldo.py. Falta almacenamiento independiente, cuotas y ensayo cronometrado en otra instancia. |
| 9 | A09 | Preparado | test_operacion.py. Cron confirmado por el titular. Pendientes capacidad permanente y verificación externa. |
| 9 | M22 | Preparado | test_operacion.py y test_bloque5.py. Faltan suplente, rebotes, renovación y alertas externas. |
| 9 | A06 | Borrador | Versión 2026-12-29-borrador en test_registro.py y navegador_api.py. Falta domicilio y validación de responsables y texto. |
| 9 | A07 | Borrador y controles | 029 y 030, test_bloque7.py y navegador_api.py. Falta revisar términos, domicilio, IVA y facturación. |
| 9 | M23 | Preparado | test_privacidad.py y navegador_api.py. Ensayo en datos ficticios, verificación manual y revisión de copias pendientes. |
| 9 | B09 | Corregido | test_contactos.py y navegador_api.py. Verificar destinos de cada entorno sin publicar el buzón operativo. |

## Dependencias

- M18 y A16 preceden a cualquier migración nueva.
- A11 y M07 deben evitar repetir escrituras de resultado desconocido.
- A15 precede a A10. M14 precede a M31 y A14. Coordinar M13 con M32.
- A05 precede a A04, M16, M17 y B01. Conservar la continuidad de citas de A02.
- M28 va después del bloque 6. El bloque 9 se trabaja con el responsable.

## Verificación externa para el bloque 9

- Confirmar con el responsable si el proxy de entrada permite replicar los topes de A13. El límite de la API es 65 536 bytes, salvo PUT de logo y portada, con 1 114 112 bytes por formulario y 1 048 576 por archivo. No se ha cambiado infraestructura.
- M18. En el bloque 9 confirmar las reglas de protección de main y que los proveedores exijan Pruebas en verde para el SHA exacto antes de desplegar. Un workflow por sí solo no activa esa política.
- A16. La huella 018 era el requisito del bloque 2. Para el bloque 9 conciliar la huella inicial 028 y luego 029 y 030 en la base de destino y conservar el registro JSON por entorno. No se consultó Aiven ni se atribuyeron fechas de ejecución a migraciones históricas.
- B08. Revisar la publicación del parche y la decisión sobre la promoción con el responsable en el bloque 9 si el aviso persiste. Retirar la excepción al instalar el parche. La auditoría sigue activa y la excepción vence el 09/01/2027 UTC.
- A12. Autorizar y configurar el origen del preview y su API aislada en Pages. Verificar con datos sintéticos y revisar CORS antes de habilitarlo.
- M29. Antes de integrar, confirmar que el entorno de destino tiene una clave de cotización independiente y válida, sin copiar ni compartir valores.

## Seguimiento de A12

Corregida la regresión de vistas sociales y manifest en Workers. Ambas Functions usan `redirect: "manual"` y rechazan respuestas sin `ok`. Pruebas de integración en workerd mediante Miniflare, con logo, iconos y respuestas 301, 302, 307, 308, 404 y 503. Los fetch del navegador permanecen intactos.

## Antes de integrar el bloque 3

Con respaldo y la versión 018 verificada, aplicar en orden `019_movimientos_cita.sql` y `020_intentos_reserva.sql` desde `db/migraciones/`. Verificar cada paso con `python esquema.py --base "$DB_NAME" --esperada 019` y después con `--esperada 020`. Estas pruebas se hicieron en MySQL desechable. No se verificó el destino real. Las pantallas abiertas antes de la actualización deben recargarse para enviar la versión de la cita y del horario.

Para probar, abrir la misma cita en el panel y en el enlace privado. Moverla en una pantalla y comprobar que la segunda pide recargar. Verificar que retirar el servicio pide confirmación y conserva la cita. Bloquear el número y comprobar que solo el dueño puede moverla. En el panel, probar ayer, hoy y mañana y consultar las fechas anteriores en `movimientos_cita`.

## Antes de integrar el bloque 4

Ver [acceso, DNS, activación y orden de despliegue](acceso.md). Con 020 verificada y respaldo, aplicar 021, 022 y 023 antes de fusionar. Los ensayos se limitan a MySQL desechable. Probar el correo, los dos factores y los respaldos con cuentas controladas. La verificación de TLS por dominio, Google real, Resend y el proxy requiere un entorno autorizado.

En el bloque 9 se documentaron la retención y los procedimientos de identidad en [acceso](acceso.md). Faltan las comprobaciones externas de proxies, buzones, retención y custodia de claves.

## Antes de integrar el bloque 5

No hay migraciones nuevas. Se reutiliza la 023. Ver [operación y pruebas](abuso-y-avisos.md). Coordinar las dos versiones del alta por el nuevo campo de confirmación de WhatsApp y recargar formularios anteriores. Publicar el cliente y la API antes de configurar Turnstile. Mantener las claves fuera del repositorio.

Quedan pendientes la comprobación con claves reales del widget, revisión de privacidad del proveedor y prueba en dispositivos. Se aplazan la verificación por código y los recordatorios automáticos. Se acepta M12 con el detalle actual en la pantalla bloqueada.

## Antes de integrar el bloque 6

No hay migraciones ni variables nuevas. La API publica el último día permitido en cada canal y valida también las escrituras. Si se actualizan por separado, publicar primero la API y luego la web. Las citas existentes fuera del horizonte público se conservan. El límite aplica a la nueva fecha elegida.

Revisar en teléfono la primera tarjeta, el calendario plegable y el retorno al botón de origen al cerrar una ventana. Con TalkBack o VoiceOver, comprobar que cada error de acceso se oye una vez y que el enlace junto al QR puede copiarse. Chromium comprueba las etiquetas, los roles y las actualizaciones del mensaje, sin reproducir la voz de un lector real.

## Bloque 7 · Alta y suscripciones

Antes de integrar, seguir la [guía de actualización y pruebas](suscripciones.md). La secuencia desde 023 es 024 → 025 → 026 → 027. Comprobar la versión de destino y el respaldo antes de cambiar de esquema. No hay claves nuevas. A02 conserva la consulta y cancelación de citas al vencer.

## Bloque 8 · Calidad y escala

Antes de integrar, comprobar el respaldo y el esquema 027. Aplicar únicamente 028 desde esa versión y verificar el resultado según [base de datos](base-de-datos.md). Desplegar API y luego web. Conservar la hora del centro para la suscripción. No hay claves nuevas.

Para reproducir las pruebas de presión y primera carga, consultar [operación](seguridad-y-operacion.md) y [pruebas](../tests/README.md). Pendientes externos para la revisión final del bloque 9 incluyen las cuotas reales, los teléfonos físicos, el lector de pantalla y la conectividad real. El CI se ejecuta con datos desechables.

## Bloque 9 · Operación y privacidad

- Desde 028, verificar la copia y aplicar [029](../db/migraciones/029_evidencia_cobro.sql) y después [030](../db/migraciones/030_condiciones.sql) antes de integrar. Comprobar el esquema exacto y actualizar primero la API y después la web. Ver [base de datos](base-de-datos.md) y [suscripciones](suscripciones.md).
- Aviso y condiciones en borrador. Faltan domicilio y revisión del responsable. IVA y facturación pendientes del contador. Los recibos internos no son CFDI. Confirmar la evidencia de aceptación de la oferta por separado.
- [Operación](operacion.md) recoge las pruebas de correo y cron comunicadas por el titular. Verificar aparte la protección de main, el control del despliegue por SHA, proxies, cuotas, secretos y contactos en destino. Faltan custodia y almacenamiento independiente, simulacro cronometrado, suplente y entrega de alertas.
- [Bajas](bajas.md) requiere revisión manual y expediente por caso. Sin eliminación automática. M08 mantiene la doble captura y la revisión manual, sin proveedor de códigos. M12 conserva el detalle de las notificaciones por decisión del titular. Quedan las pruebas de dispositivos y la revisión de proveedores.
- B08 continúa con la excepción temporal documentada para Pillow 13.0.0 hasta 2027-01-09. PyPI aún no ofrecía 13.1.0 al revisar. Mantener la auditoría y retirar la excepción al actualizar. En la prueba de volumen del bloque 5 se selecciona el primer vencimiento por orden.

### Comprobación de los 29 acuerdos

Prevalecen las correcciones del titular sobre las recomendaciones iniciales. Los controles que dependen de un operador requieren intervención manual.

| Puntos | Resultado comprobable en la rama | Falta fuera de la rama |
| --- | --- | --- |
| 1–5 | Identidad como persona física, Sancodex, alcance por responsable, proveedores, contactos públicos y variables privadas. [Operación](operacion.md) | Domicilio, revisión del aviso y validación de buzones privados |
| 6–9 | Solo $199, Equipo $279, Negocio $379 y fundador $169 en MXN al mes. Prueba sin tarjeta de 15 días. Transferencia y Mercado Pago manuales. Consulta y cancelación tras vencer | Validar IVA y verificar cada ingreso |
| 10–14 | [Suscripciones](suscripciones.md). Causas de reembolso, recibos sin valor de CFDI, primera respuesta en un día hábil sin horario fijo, preaviso manual de 30 días y condiciones versionadas separadas del aviso | Facturación, textos aprobados, preaviso y evidencia externa por pago |
| 15–16 | [Bajas](bajas.md). Aviso a los 90 días para pruebas, suscripciones y cortesías vencidas y a los 24 meses para citas. Salida en 30 días, copias externas 30 días, registros técnicos de seguridad 90 días. Revisión manual sin borrado automático | Plazos contables y revisión de conservación de los proveedores |
| 17–20 | ZIP con guía, CSV, JSON e imágenes propias para el negocio. Solicitud individual limitada a citas verificadas. Pausa pública opcional, bloqueo y eliminación con aprobación independiente | Identidad, comunicación, entrega cifrada y conciliación de cada caso |
| 21–24 | [Acceso](acceso.md). Recuperación manual del dueño y emergencia del superadmin. Se mantienen doble captura comercial y recordatorios manuales | Ensayo de emergencia, verificación por código y mensajes automáticos aplazados |
| 25–27 | [Monitor y alertas](operacion.md). Alexis atiende incidentes. Umbrales y recuperación probados con datos simulados | Programar controles y confirmar recepción y canal alternativo. Designar suplente |
| 28–29 | [Respaldo y restauración](base-de-datos.md). Copias cifradas, control de integridad y ensayo local. RPO y RTO internos de 24 h cada uno | Almacenamiento independiente y simulacro cronometrado. Sin activación automática |

La comprobación local cubre aislamiento, caché y sesión, límites, proxies simulados, navegador y bases desechables. Antes de lanzar quedan la protección de main, despliegues condicionados al CI, cuotas y capacidad permanente, TLS y proxies reales, preview aislado, Turnstile, push en dispositivos y accesibilidad con TalkBack o VoiceOver. Las pruebas locales no acreditan estas configuraciones.
