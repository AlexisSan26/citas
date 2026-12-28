# Arquitectura actual de Agenda Ya

## Topología

La interfaz corre en el navegador. Tanto el navegador como las Pages Functions pueden consultar la API por HTTPS.

```mermaid
flowchart TD
    navegador["Navegador y PWA"] -->|HTTPS| pages["Cloudflare Pages"]
    navegador -->|HTTPS| api["FastAPI en Render"]
    pages -->|HTTPS| api
    api -->|TLS MySQL| db["Aiven MySQL 8"]
```

| Componente | Responsabilidad |
|---|---|
| `web/` y `functions/` | Interfaz estática, rutas por negocio, metadatos para compartir y manifiesto del panel. |
| `main.py` y `auth.py` | Composición de la API, cabeceras, CORS, registro de peticiones, sesiones y verificación de identidades. |
| `routers/` | Contratos HTTP de reserva pública, panel del dueño, alta y superadministración. |
| `reglas_citas.py`, `disponibilidad.py` y `cotizaciones.py` | Selección válida, cálculo de horarios, revalidación de paquetes y firma de cotizaciones. |
| `database.py` y `db/` | Pool y acceso a MySQL. El esquema y su historial se versionan como SQL. |
| `push.py` y `web/sw.js` | Envío de avisos al dueño y apertura del panel al tocar un aviso. |

## Límites de responsabilidad actuales

- Cloudflare Pages sirve archivos estáticos y reescribe rutas amigables; no sustituye al backend.
- El navegador no es autoridad para precio, duración, tenant ni disponibilidad.
- FastAPI valida las operaciones y ejecuta transacciones.
- MySQL conserva el estado comercial y de reservas.
- Render ejecuta el backend; el número de procesos y su pool determinan el máximo de conexiones a MySQL.
- Web Push informa al propietario. El flujo de recordatorios al cliente abre WhatsApp para envío manual.

## Endpoints principales

### Identidad
- `POST /login`
- `POST /auth/google`
- `POST /auth/google/registro`
- `GET /yo`
- `PUT /yo/password`

### Público
- `GET /publico/{slug}`
- `GET /publico/{slug}/imagen/{tipo}`
- `GET /publico/{slug}/icono/{lado}`
- `POST /publico/{slug}/cotizar`
- `GET /publico/{slug}/horas_libres`
- `POST /publico/{slug}/agendar`
- `GET /cita/{token}`
- `GET /cita/{token}/horas_libres`
- `POST /cita/{token}/cancelar`
- `POST /cita/{token}/reprogramar`

### Panel

| Operación | Rutas principales |
|---|---|
| Consultar agenda | `GET /panel/agenda` admite fecha, rango de 1 a 14 días y filtro de prestador. |
| Cotizar, consultar horas y agendar | `POST /panel/cotizar`, `GET /panel/horas_libres` y `POST /panel/citas`. |
| Reprogramar o cambiar estado | `PUT /panel/citas/{id_cita}/reprogramar` y `PUT /panel/citas/{id_cita}/estado`. |
| Preparar y marcar recordatorios | `GET /panel/recordatorios` y `PUT /panel/recordatorios/{id_cita}/enviado`. |

El panel también administra servicios, prestadores, horarios, bloqueos, teléfonos bloqueados, apariencia, imágenes y suscripciones push del negocio.

### Superadministración
- Alta/listado de negocios.
- Activación, vencimiento y restablecimiento de contraseña.
- Catálogo, equipo y horarios por negocio.

## Operación de reservas

1. En la página pública se elige servicio o variante, extras opcionales, prestador, día y hora. El resumen presenta la selección antes de confirmar. En la agenda del dueño, el calendario y los filtros permiten consultar el día y el equipo. Elegir una hora libre precarga fecha, hora, prestador y servicio en la cita manual.
2. La asignación del servicio raíz habilita sus variantes activas. Cuando hay variantes activas se selecciona una para las reservas nuevas. Los extras activos pertenecen al servicio raíz y se suman al precio y duración del servicio o variante.
3. Una reserva con extras requiere una cotización firmada, vinculada al negocio, al prestador y a la selección. La consulta de horas y la confirmación revalidan los valores con el catálogo. Si los valores cotizados difieren del paquete vigente, la API devuelve `409` y se debe volver a cotizar.
4. La disponibilidad usa los horarios del prestador, sus bloqueos y las citas activas. La API comunica y valida el último día para reservar o mover, hoy más 29 días para el cliente y más 60 para el dueño, inclusive. Los inicios siguen intervalos de 30 minutos y se agrega el fin de una cita activa en :15 o :45 si cabe el servicio completo, con la antelación de cada canal y la hora de negocio en UTC−6. Al confirmar, el backend comprueba el intervalo otra vez en una transacción. El bloqueo de fila del prestador serializa los cambios y el índice único de hora de inicio activa añade otra defensa.
5. La cita guarda el precio, intervalo y detalle histórico de los extras. Reprogramar calcula las horas con esa duración original y vuelve a validar el hueco. Una cita puede terminar a las `24:00` del día elegido. El enlace de gestión pública lleva el token en el fragmento `#t=` y permite consultar, reprogramar o cancelar.

La agenda muestra la próxima cita arriba, deja las citas pasadas que aún están activas como **Pendiente de cierre** y agrupa citas completadas y canceladas en el historial. El panel móvil ofrece navegación inferior. La página pública mantiene el resumen y el avance de la reserva visibles según el paso. El [recorrido de navegador](../tests/README.md#navegador) cubre ambos tamaños de pantalla.

## Decisiones de evolución

1. Mantener el monolito modular mientras el dominio y el volumen lo permitan.
2. Mantener MySQL como fuente de verdad.
3. Reforzar constraints multi-tenant sin depender exclusivamente de validaciones Python.
4. Mantener migraciones manuales en `db/migraciones/`; nunca ejecutar cambios en Aiven desde CI.
5. Mantener el frontend estático mientras entregue la UX requerida; un framework nuevo requiere beneficio medible.
6. Evitar colas y microservicios hasta tener tareas asíncronas fiables y métricas que lo justifiquen.
