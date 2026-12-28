// Avisos push: el dueño recibe una notificación en el celular cuando un cliente agenda.
// El botón vive en el menú (#menu-avisos). Requiere https (en local solo funciona en localhost).

const _esIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const _instalada = () => window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const _avisosSoportados = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

function _llaveAUint8(base64url) {
    const relleno = "=".repeat((4 - (base64url.length % 4)) % 4);
    const crudo = atob((base64url + relleno).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(crudo, c => c.charCodeAt(0));
}

async function _suscripcionActual() {
    const reg = await navigator.serviceWorker.getRegistration();
    return reg ? reg.pushManager.getSubscription() : null;
}

let revisionAvisos = 0;

function estadoAvisos(local, sincronizado, texto) {
    const boton = document.getElementById("menu-avisos");
    boton.dataset.activos = sincronizado ? "1" : "";
    boton.querySelector("span").textContent = sincronizado ? "Desactivar avisos de citas"
        : local ? "Volver a sincronizar avisos" : "Activar avisos de citas";
    document.getElementById("estado-avisos").textContent = texto;
    document.getElementById("probar-avisos").hidden = !sincronizado;
}

async function probarAvisos() {
    const boton = document.getElementById("probar-avisos");
    if (boton.disabled) return;
    boton.disabled = true;
    const sesion = sesionCachePanel;
    try {
        const sub = await _suscripcionActual();
        if (!cachePanelVigente(sesion)) return;
        if (!sub) return estadoAvisos(false, false, "Sin suscripción en este dispositivo.");
        const r = await api("/panel/push/probar", "POST", { endpoint: sub.endpoint });
        if (cachePanelVigente(sesion)) document.getElementById("estado-avisos").textContent = r.mensaje;
    } catch (e) {
        if (!cachePanelVigente(sesion)) return;
        if (e.status === 410 || e.status === 404) {
            estadoAvisos(true, false, e.message);
            if (e.status === 410) await (await _suscripcionActual())?.unsubscribe().catch(() => {});
        } else document.getElementById("estado-avisos").textContent = e.message;
    } finally {
        boton.disabled = false;
    }
}

async function alternarAvisos() {
    cerrarMenu();
    if (!_avisosSoportados()) {
        mostrarToast(_esIOS() && !_instalada()
            ? "En iPhone: toca Compartir → «Agregar a pantalla de inicio» y abre Agenda Ya desde ahí."
            : "Este navegador no permite avisos.", true);
        return;
    }
    const boton = document.getElementById("menu-avisos");
    if (boton.disabled) return;
    const sesion = sesionCachePanel;
    const revision = ++revisionAvisos;
    boton.disabled = true;
    try {
        if (boton.dataset.activos) {
            const sub = await _suscripcionActual();
            if (!cachePanelVigente(sesion)) return;
            if (sub) {
                await api("/panel/push/desuscribir", "POST", { endpoint: sub.endpoint });
                if (!await sub.unsubscribe()) throw new Error("No se confirmó la baja local.");
            }
            if (cachePanelVigente(sesion)) {
                estadoAvisos(false, false, "Avisos desactivados.");
                mostrarToast("Avisos desactivados");
            }
        } else {
            if ((await Notification.requestPermission()) !== "granted") {
                throw new Error("Los avisos están bloqueados en el navegador.");
            }
            if (!cachePanelVigente(sesion)) return;
            const { clave } = await api("/panel/push/clave");
            const reg = await navigator.serviceWorker.ready;
            const sub = await reg.pushManager.getSubscription() ||
                await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: _llaveAUint8(clave) });
            if (cachePanelVigente(sesion) && await registrarAvisos(sub, sesion, revision)) mostrarToast("Dispositivo sincronizado. Puedes probarlo en el menú.");
        }
    } catch (e) {
        if (cachePanelVigente(sesion)) {
            estadoAvisos(false, false, "Sin sincronización confirmada.");
            mostrarToast(e.message, true);
        }
    } finally {
        boton.disabled = false;
    }
}

async function registrarAvisos(sub, sesion, revision) {
    const vigente = () => revision === revisionAvisos && cachePanelVigente(sesion);
    estadoAvisos(true, false, "Suscripción local. Sincronizando…");
    try {
        const r = await api("/panel/push/suscribir", "POST", sub.toJSON());
        if (!vigente()) return;
        if (!r.configurado) throw new Error();
        estadoAvisos(true, true, "Dispositivo sincronizado. Entrega sin comprobar.");
        return true;
    } catch {
        if (!vigente()) return;
        estadoAvisos(true, false, "Suscripción local. Sincronización pendiente.");
        mostrarToast("No se confirmaron los avisos. Revisa el menú.", true);
    }
}

// Al cerrar sesión: este dispositivo deja de recibir los avisos del negocio.
// Va con originalFetch y el token que se está por borrar (con api() un token vencido daría 401,
// que vuelve a llamar a cerrarSesion y haría un ciclo). La suscripción del navegador se conserva:
// al volver a entrar, sincronizarAvisos() la registra de nuevo sin pedir permiso otra vez.
async function quitarAvisosDeEsteDispositivo(token) {
    let sub = null;
    try {
        if (!_avisosSoportados()) return;
        sub = await _suscripcionActual();
    } catch (e) {
        return;
    }
    if (!sub) return;

    // Primero se revoca en el navegador. Así, incluso sin red o con JWT vencido,
    // este dispositivo deja de recibir avisos antes de que otra cuenta use el panel.
    try { await sub.unsubscribe(); } catch (e) {}

    // La baja remota limpia la fila del usuario. Es secundaria: el endpoint local
    // ya quedó revocado aunque el servidor no responda o rechace el token.
    if (!token) return;
    try {
        await originalFetch(`${API_URL}/panel/push/desuscribir`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
            body: JSON.stringify({ endpoint: sub.endpoint }),
            keepalive: true
        });
    } catch (e) {}
}
// Al entrar al panel se comprueba también el registro remoto.
async function sincronizarAvisos() {
    const sesion = sesionCachePanel;
    const revision = ++revisionAvisos;
    estadoAvisos(false, false, "");
    if (!_avisosSoportados() || Notification.permission !== "granted") return;
    try {
        const sub = await _suscripcionActual();
        if (sub && revision === revisionAvisos && cachePanelVigente(sesion)) await registrarAvisos(sub, sesion, revision);
    } catch {
        if (revision === revisionAvisos && cachePanelVigente(sesion)) estadoAvisos(false, false, "Sin sincronización confirmada.");
    }
}
