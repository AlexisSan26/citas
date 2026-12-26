# Preparación para producción de Agenda Ya

Este procedimiento permite ensayar un candidato de la rama `evolucion-profesional-agenda-ya` y registrar la decisión de salida. El ensayo usa servicios aislados, datos sintéticos y el SHA exacto del candidato.

## Validar el candidato

1. Registrar el SHA y correr [la suite local](../tests/README.md). El flujo **Pruebas** incluye un disparador manual, que GitHub habilita al tenerlo en la rama predeterminada. Una vez disponible, seleccionar la rama del candidato al ejecutar el flujo. En todos los modos se prueban el fixture y el esquema migrado con MySQL 8.4 y TLS. Exigir un resultado satisfactorio para el SHA que se va a desplegar. Registrar el resultado de Python, JavaScript y el recorrido en navegador. [Requisitos del disparador manual en GitHub](https://docs.github.com/es/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
2. Confirmar que `COTIZACION_SECRET` sea aleatoria, independiente de `SECRET_KEY` y de al menos 32 caracteres. No registrar su valor. Fuera de desarrollo, la API debe rechazar el arranque si falta, es corta o coincide con la clave de sesión. Comprobar también la cotización y reserva sin extras. Ejecutar la [prueba de arranque con TLS](../tests/README.md#arranque-en-modo-producción-con-tls). Deben pasar el arranque de Uvicorn, `GET /`, `GET /salud`, la respuesta CORS al origen HTTPS permitido y la ausencia de cabecera de permiso para el origen local. Guardar la evidencia junto con el SHA.
3. Configurar el preview aislado según el README. Comprobar en la pestaña Red que `/entorno.js`, el panel (`/negocio`), `/admin`, las invitaciones y la página pública (`/{slug}`) solo usan la API sintética. Revisar también los metadatos al compartir y el manifiesto. Probar una reserva con variante y extra, su reprogramación y cancelación y la agenda del dueño. Verificar que base, secretos y suscripciones sean exclusivos del preview. Un host sin configurar debe devolver 403 en `/entorno.js` sin llamar a la API.

## Evidencia para decidir la salida

| Área | Evidencia requerida |
|---|---|
| Render | Identificar el servicio, branch, SHA desplegado, comando de arranque, workers y health check. Confirmar configuración de secretos sin copiar valores al registro. `/` comprueba el proceso y `/salud` comprueba también MySQL. |
| Cloudflare Pages | Confirmar el branch y el despliegue que atiende cada dominio, directorio `web`, Pages Functions, URLs de API y orígenes CORS. Verificar cabeceras en archivos estáticos y rutas dinámicas. La validación de CSP y HSTS requiere probar antes las dependencias y dominios afectados. |
| Aiven | Comparar el esquema activo con el que espera el candidato, incluida la evidencia de 019 y el [inventario](migraciones.md). Registrar la cuota real y contrastarla con el [presupuesto de conexiones](base-de-datos.md#capacidad-de-conexiones), incluidos los demás consumidores y el solapamiento de despliegues. |
| Recuperación | Registrar retención, punto recuperable, resultado del [ensayo de restauración aislada](base-de-datos.md#respaldos-y-restauración) y los objetivos de tiempo (RTO) y pérdida de datos admisible (RPO). |
| Operación | Acordar quién recibe alertas de disponibilidad, latencia, 5xx/429, saturación del pool y fallos push. Medir en un entorno aislado con carga representativa. El keep-alive existente envía tráfico periódico. |
| Avisos | Si se ofrecen Web Push, confirmar instalación, permiso y entrega en dispositivos Android, iOS y escritorio. Verificar que tocar el aviso abre el panel y que el envío de WhatsApp se mantiene manual. |
| Registro autónomo | Para autorizar la apertura pública, publicar el aviso definitivo y resolver cómo se registra la aceptación. La verificación del alta y la habilitación pública se autorizan por separado. |

Registrar para cada punto el resultado, la fecha, el responsable y la referencia a su evidencia. Aprobar la salida solo con los puntos aplicables validados y la decisión registrada. El estado de 019 en Aiven y cualquier trabajo que requiera acceso a proveedores se trata como pendiente hasta obtener evidencia.

## Preparar la reversión

Registrar antes de cualquier salida el SHA y los identificadores de los despliegues estables de API y Pages. Confirmar que el código anterior sigue siendo compatible con el esquema que tendría la base al revertir.

Los fallos de salud persistentes, las reservas que dejan de funcionar y los errores de compatibilidad entre frontend y API justifican pausar la salida. Si se autoriza la reversión, recuperar las versiones estables compatibles en los proveedores afectados y volver a comprobar salud, carga del panel y reserva. Si el esquema cambió, evaluar su compatibilidad por separado con el responsable de base de datos. Un rollback de código deja intactos el esquema y los datos.
