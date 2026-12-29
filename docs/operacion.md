# Operación de Agenda Ya · 29 de diciembre de 2026

## A09 · Disponibilidad y recuperación

Alexis Sanchez Portilla atiende los incidentes. El titular confirmó un cron con correo de fallo. Falta acreditar su destino, intervalo y una alerta de extremo a extremo. Configurar un monitor independiente contra `GET /salud` por HTTPS con validación TLS, sin redirecciones. Propuesta de intervalo de cinco minutos y aviso al primer fallo y recuperación. Exigir estado 200 y JSON de salud. La raíz no comprueba MySQL. No registrar cuerpos ni direcciones con credenciales.

- Probar desde fuera del proceso con `python -m scripts.monitor "$URL_SALUD"`. La salida distinta de cero requiere atención. Ensayar con un destino aislado que responda 503 y luego 200. Registrar recepción y recuperación sin provocar una caída real.
- Verificar por separado tras cada despliegue con `python -m scripts.monitor "$URL_SALUD" --revision "$SHA_COMPLETO"` desde el mismo commit. Compara la revisión informada por RENDER_GIT_COMMIT y las versiones del esquema requeridas y observadas al arrancar. Si falta una cabecera, investigar. Una ampliación compatible puede dar alerta sin detener la API. Verificar el estado actual con el CLI de esquema bajo autorización.
- Si la API no responde, consultar estado del proveedor, reinicios, pool y TLS. Si falla tras una entrega, detener cambios y conservar o recuperar la última revisión compatible. Revisar posibles escrituras antes de reintentar cobros o reservas. Escalar al proveedor si falla la infraestructura. Confirmar salud estable y conciliación antes de cerrar.
- Sigue pendiente contratar capacidad permanente, separar cuotas de Caja Rápida y medir disponibilidad real. El cron no sustituye capacidad reservada. No se activó ni modificó ningún proveedor.
