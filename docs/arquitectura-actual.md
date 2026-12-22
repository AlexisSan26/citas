# Arquitectura actual de Agenda Ya

## Topología

```text
Cliente / navegador
   |
   | HTTPS
   v
Cloudflare Pages
   |-- web/ (HTML, CSS, JavaScript, PWA)
   |-- functions/[slug].js (ruta pública /{slug}, Open Graph)
   |-- functions/negocio/[[slug]].js (panel /negocio/{slug}, manifest)
   |
   | HTTPS API
   v
Render: FastAPI
   |-- auth.py / JWT / Google OAuth
   |-- routers/publico.py
   |-- routers/panel.py
   |-- routers/admin.py
   |-- routers/registro.py
   |-- disponibilidad.py
   |-- push.py
   |
   | TLS MySQL
   v
Aiven MySQL 8 / InnoDB
   |-- esquema citas
   |-- tablas multi-negocio
   |-- migraciones SQL manuales
```

## Límites de responsabilidad actuales

- Cloudflare Pages sirve archivos estáticos y reescribe rutas amigables; no sustituye al backend.
- El navegador no es autoridad para precio, duración, tenant ni disponibilidad.
- FastAPI valida las operaciones y ejecuta transacciones.
- MySQL conserva el estado comercial y de reservas.
- Render ejecuta el backend; el número de procesos y su pool determinan el máximo de conexiones a MySQL.
- Web Push es un canal de notificación al propietario, no un proveedor de mensajería WhatsApp.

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
- `GET /publico/{slug}/horas_libres`
- `POST /publico/{slug}/agendar`
- `GET /cita/{token}`
- `GET /cita/{token}/horas_libres`
- `POST /cita/{token}/cancelar`
- `POST /cita/{token}/reprogramar`

### Panel
- Agenda, estados de cita, alta y reprogramación manual.
- Recordatorios WhatsApp preparados y marca de enviado.
- Servicios, prestadores, horarios, bloqueos, teléfonos bloqueados.
- Apariencia, imágenes y suscripciones push.

### Superadministración
- Alta/listado de negocios.
- Activación, vencimiento y restablecimiento de contraseña.
- Catálogo, equipo y horarios por negocio.

## Operación de reservas

La reserva no se basa únicamente en la lista de horas enviada al navegador. El backend vuelve a validar la hora dentro de una transacción. La fila del prestador actúa como punto de serialización para las reservas de ese profesional; el índice UNIQUE de la hora inicial activa sirve como defensa adicional. La disponibilidad descuenta horarios, bloqueos y citas activas.

## Decisiones de evolución

1. Mantener el monolito modular mientras el dominio y el volumen lo permitan.
2. Mantener MySQL como fuente de verdad.
3. Reforzar constraints multi-tenant sin depender exclusivamente de validaciones Python.
4. Mantener migraciones manuales en `db/migraciones/`; nunca ejecutar cambios en Aiven desde CI.
5. Mantener el frontend estático mientras entregue la UX requerida; un framework nuevo requiere beneficio medible.
6. Evitar colas y microservicios hasta tener tareas asíncronas fiables y métricas que lo justifiquen.
