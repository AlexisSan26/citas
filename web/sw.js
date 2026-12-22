// Service worker del panel: recibe los avisos push aunque la app esté cerrada.
// No guarda nada en caché a propósito: así el panel siempre carga la versión más reciente.

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});   // sin esto algunos Android no ofrecen «Instalar app»

self.addEventListener("push", event => {
    let aviso = {};
    try { aviso = event.data.json(); } catch (e) { /* aviso sin datos: se muestra el texto de abajo */ }
    event.waitUntil(self.registration.showNotification(aviso.titulo || "Nueva cita", {
        body: aviso.cuerpo || "Abre Agenda Ya para verla.",
        icon: "/icons/icon-192.png",
        data: { url: aviso.url || "/negocio" },
    }));
        // Si el panel está abierto, que actualice la agenda sin esperar.
    event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true })
        .then(ventanas => ventanas.forEach(v => v.postMessage("cita-nueva"))));
});

// Al tocar el aviso: si la app ya está abierta se trae al frente; si no, se abre.
self.addEventListener("notificationclick", event => {
    event.notification.close();
    const destino = new URL((event.notification.data || {}).url || "/negocio", self.location.origin).href;
    event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async ventanas => {
        for (const v of ventanas) {
            if ("navigate" in v && "focus" in v) {
                const actualizada = await v.navigate(destino);
                return (actualizada || v).focus();
            }
        }
        return self.clients.openWindow(destino);
    }));
});