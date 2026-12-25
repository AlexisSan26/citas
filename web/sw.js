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
        icon: "/icons/icon-192-v2.png",
        data: { url: aviso.url || "/negocio" },
    }));
    // Solo el panel necesita refrescar la agenda.
    event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true })
        .then(ventanas => ventanas.filter(v => esVentanaPanel(v.url)).forEach(v => v.postMessage("cita-nueva"))));
});

// Solo se permite volver al panel propio. El contenido push no debe poder abrir
// otro origen ni rutas arbitrarias aunque el payload llegue malformado.
function esRutaPanel(ruta) {
    const reservados = ["panel", "cita", "index", "admin", "api", "css", "js", "static", "assets", "privacidad",
        "cuenta", "vendor", "icons", "www", "agenda", "citas", "caja", "paginas", "mail", "app"];
    const slug = ruta.slice(1).replace(/\/$/, "").toLowerCase();
    return slug.length >= 2 && slug.length <= 60 && /^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug)
        && !reservados.includes(slug);
}

function destinoNotificacion(valor) {
    const fallback = "/negocio";
    try {
        const destino = new URL(typeof valor === "string" ? valor : fallback, self.location.origin);
        if (destino.origin !== self.location.origin || !esRutaPanel(destino.pathname)) return fallback;
        return destino.pathname.replace(/\/$/, "");
    } catch (e) {
        return fallback;
    }
}

// Al tocar el aviso se conserva la pestaña pública de reservas.
function esVentanaPanel(valor) {
    try {
        const url = new URL(valor);
        if (url.origin !== self.location.origin) return false;
        return url.hostname === "agenda.sancodex.com" ? esRutaPanel(url.pathname)
            : /^\/panel(?:\.html)?\/?$/.test(url.pathname);
    } catch (e) {
        return false;
    }
}

self.addEventListener("notificationclick", event => {
    event.notification.close();
    const ruta = self.location.origin === "https://agenda.sancodex.com"
        ? destinoNotificacion(event.notification.data?.url) : "/panel.html";
    const destino = new URL(ruta, self.location.origin).href;
    event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async ventanas => {
        const paneles = ventanas.filter(v => esVentanaPanel(v.url) && typeof v.focus === "function");
        const coincide = v => new URL(v.url).pathname.replace(/\/$/, "") === ruta;
        const exactas = paneles.filter(coincide);
        const otras = paneles.filter(v => !coincide(v));
        for (const ventana of [...exactas, ...otras]) {
            try {
                if (coincide(ventana) || ruta === "/negocio") return await ventana.focus();
                const actualizada = await ventana.navigate?.(destino);
                if (actualizada) return await actualizada.focus();
            } catch (e) { /* la ventana pudo cerrarse mientras llegaba el aviso */ }
        }
        return self.clients.openWindow(destino);
    }));
});
