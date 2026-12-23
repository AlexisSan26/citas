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

async function actualizarBotonAvisos() {
    const boton = document.getElementById("menu-avisos");
    if (!boton) return;
    let activos = false;
    try { activos = _avisosSoportados() && Notification.permission === "granted" && !!(await _suscripcionActual()); } catch (e) {}
    boton.innerHTML = activos
        ? '<i class="bi bi-bell-slash" aria-hidden="true"></i><span>Desactivar avisos de citas</span>'
        : '<i class="bi bi-bell" aria-hidden="true"></i><span>Activar avisos de citas</span>';
    boton.dataset.activos = activos ? "1" : "";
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
    try {
        if (boton.dataset.activos) { await _desactivarAvisos(); mostrarToast("Avisos desactivados"); }
        else { await _activarAvisos(); mostrarToast("Listo: te avisaremos cuando agenden una cita"); }
    } catch (e) {
        mostrarToast(e.message || "No se pudieron activar los avisos", true);
    }
    await actualizarBotonAvisos();
}

async function _activarAvisos() {
    // El permiso se pide aquí, justo después de tocar el botón (si no, el navegador lo bloquea).
    if ((await Notification.requestPermission()) !== "granted") {
        throw new Error("Los avisos están bloqueados. Actívalos en los ajustes del navegador para este sitio.");
    }
    const { clave } = await api("/panel/push/clave");
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: _llaveAUint8(clave) });
    await api("/panel/push/suscribir", "POST", sub.toJSON());
}

async function _desactivarAvisos() {
    const sub = await _suscripcionActual();
    if (!sub) return;
    await api("/panel/push/desuscribir", "POST", { endpoint: sub.endpoint });
    await sub.unsubscribe();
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
// Al entrar al panel (y al cambiar la contraseña): si el permiso ya estaba dado y el navegador tiene
// suscripción, se registra de nuevo en el servidor. No pide permiso ni muestra nada.
// Si el dueño tocó «Desactivar avisos», la suscripción del navegador ya no existe y aquí no se hace nada.
async function sincronizarAvisos() {
    try {
        if (!_avisosSoportados() || Notification.permission !== "granted") return;
        const sub = await _suscripcionActual();
        if (sub) await api("/panel/push/suscribir", "POST", sub.toJSON());
    } catch (e) {}
    await actualizarBotonAvisos();
}

actualizarBotonAvisos();