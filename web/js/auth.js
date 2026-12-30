// ───────── Utilidades compartidas por todas las pantallas ─────────
function esc(texto) {
    return String(texto ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function hoyMX(zona = zonaPanel()) {
    return new Date().toLocaleDateString("en-CA", { timeZone: zona });  // AAAA-MM-DD
}

function sumarDias(fechaISO, n) {
    const d = new Date(fechaISO + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
}

function fechaLarga(fechaISO) {
    return new Date(fechaISO + "T12:00:00Z")
        .toLocaleDateString("es-MX", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
}

let _timerToast = null;
function mostrarToast(mensaje, esError = false) {
    const el = document.getElementById("toast");
    el.textContent = mensaje;
    el.className = "visible" + (esError ? " error" : "");
    clearTimeout(_timerToast);
    _timerToast = setTimeout(() => { el.className = ""; }, esError ? 6000 : 3000);   // un error necesita más tiempo para leerse
}

// Estado de error de una lista: dice qué pasó y deja volver a intentar (reintentar = código que recarga la lista).
function htmlEstadoError(mensaje, lista) {
    return `<div class="vacio">${esc(mensaje)}<br><button class="btn btn-outline-dark mt-3" data-panel-action="reintentar-lista" data-lista="${esc(lista)}">Reintentar</button></div>`;
}

// Al abrir una ventana el foco pasa a ella (sin abrir el teclado) y al cerrarla vuelve a donde estaba.
const _ventanasPanel = [];

function aislarVentanaPanel() {
    const actual = _ventanasPanel.at(-1)?.modal;
    document.querySelectorAll("body > :not(script, #toast)").forEach(el => {
        el.inert = !!actual && el !== actual;
    });
}
let _versionModal = 0;

// El resultado pertenece a la sesión. Solo la ventana original puede cerrarse u ofrecer un aviso.
function capturarContextoModal() {
    const version = _versionModal;
    const sesion = sesionCachePanel;
    const token = sesion?.token;
    return {
        mismaSesion: () => cachePanelVigente(sesion) && sesion.token === token,
        mismaVentana: () => version === _versionModal,
    };
}

function abrirModal(id) {
    ++_versionModal;
    const fondo = document.getElementById(id);
    if (!_ventanasPanel.some(v => v.modal === fondo)) {
        _ventanasPanel.push({ modal: fondo, origen: document.activeElement });
    }
    aislarVentanaPanel();
    fondo.classList.add("abierto");
    const caja = fondo.querySelector(".modal-caja");
    if (caja) caja.focus();
}
function cerrarModal(id) {
    ++_versionModal;
    const modal = document.getElementById(id);
    modal.classList.remove("abierto");
    modal.querySelectorAll('input[type="password"]').forEach(campo => campo.value = "");
    const indice = _ventanasPanel.findLastIndex(v => v.modal === modal);
    if (indice < 0) return;
    const [{ origen }] = _ventanasPanel.splice(indice, 1);
    aislarVentanaPanel();
    if (indice === _ventanasPanel.length && origen?.isConnected) origen.focus();
}

document.addEventListener("keydown", e => {
    if (e.defaultPrevented) return;
    const abierta = _ventanasPanel.at(-1)?.modal;
    if (e.key === "Escape") {
        if (abierta) cerrarModal(abierta.id);
        else cerrarMenu();
    } else if (e.key === "Tab" && abierta) {
        const caja = abierta.querySelector(".modal-caja");
        const controles = [...caja.querySelectorAll("input, select, textarea, button, a[href], [tabindex]")]
            .filter(el => !el.disabled && el.tabIndex >= 0 && el.getClientRects().length);
        const primero = controles[0];
        const ultimo = controles.at(-1);
        if (!primero || !caja.contains(document.activeElement) ||
            (e.shiftKey && [caja, primero].includes(document.activeElement)) ||
            (!e.shiftKey && document.activeElement === ultimo)) {
            e.preventDefault();
            ((e.shiftKey ? ultimo : primero) || caja).focus();
        }
    }
});

// ───────── Logo del negocio (barra, menú e icono de la pestaña) ─────────
function ponerLogoNegocio(url, slug) {
    const src = !url ? null : url.startsWith("/publico/") ? API_URL + url : url;
    ["barra-logo", "menu-logo"].forEach(id => {
        const img = document.getElementById(id);
        if (src) img.src = src;
        else img.removeAttribute("src");
        img.classList.toggle("d-none", !src);
    });
    document.getElementById("menu-icono").classList.toggle("d-none", !!src);
    document.getElementById("favicon").href = src || "icons/icon-192-v2.png";

    // App instalada: con logo subido usa el nombre y el icono del negocio
    if (sesionCachePanel?.borrador) slug = null;
    const partes = (url || "").match(/^\/publico\/([^/]+)\/imagen\/logo(\?.*)?$/);
    const versionIcono = new URLSearchParams(partes?.[2]);
    versionIcono.set("icono", "2");
    document.getElementById("manifiesto").href = slug && window.location.hostname === "agenda.sancodex.com"
        ? `/${encodeURIComponent(slug)}/manifest.webmanifest?${versionIcono}` : "manifest.webmanifest";
    document.getElementById("icono-apple").href = slug && partes
        ? `${API_URL}/publico/${partes[1]}/icono/192?${versionIcono}` : "icons/icon-192-apple-v2.png";
}

// ───────── Sesión ─────────
function esRenovacionPanel(sesion, token) {
    if (!sesion?.ficha || !usuarioCachePanel(token)) return false;
    const anterior = datosTokenPanel(sesion.token);
    const nuevo = datosTokenPanel(token);
    return anterior?.rol === "dueno" && nuevo.rol === "dueno" &&
        Number.isSafeInteger(nuevo.id_negocio) && nuevo.id_negocio > 0 &&
        anterior.id_usuario === nuevo.id_usuario && anterior.id_negocio === nuevo.id_negocio;
}

async function validarRenovacionPanel(sesion, token) {
    // Conserva los borradores de la misma cuenta mientras /yo verifica la nueva credencial.
    sesion.datos.delete("/yo");
    sesion.token = token;
    sesion.renovacionPendiente = token;
    const vigente = () => cachePanelVigente(sesion) && sesion.renovacionPendiente === token;
    try {
        const yo = await leerCachePanel("/yo", { forzar: true });
        if (!vigente()) return;
        sesion.renovacionPendiente = null;
        pintarFichaPanel(yo);
        // Las respuestas del token anterior se descartan. Verificar sin repetir escrituras.
        if (sesion.cambiosAgenda?.size) {
            for (const [id, cambio] of sesion.cambiosAgenda) {
                sesion.cambiosAgenda.set(id, { verificar: true, vista: cambio.vista });
            }
            cargarAgenda({ trasCambio: true });
        }
        if (!sesion.arrancando) mostrarAccesoPanel();
    } catch (e) {
        if (vigente()) mostrarErrorArranque(e);
    }
}

function sincronizarSesionEntrePestanas(e) {
    if (e.key !== TOKEN_KEY && e.key !== null) return;
    const sesion = sesionCachePanel;
    const token = localStorage.getItem(TOKEN_KEY);
    if (e.newValue !== null && sesion?.token === token) return;
    if (e.newValue !== null && esRenovacionPanel(sesion, token)) {
        validarRenovacionPanel(sesion, token);
        return;
    }
    // Un cierre o un cambio de cuenta descarta los datos del dueño anterior.
    sesionCachePanel = null;
    mostrarAccesoPanel("arranque");
    limpiarPanel();
    location.reload();
}

// Sin una capa de acceso visible, queda a la vista la pantalla del negocio.
function mostrarAccesoPanel(estado) {
    for (const nombre of ["arranque", "login", "error"]) {
        document.getElementById("pantalla-" + nombre).classList.toggle("oculto", nombre !== estado);
    }
}

function mostrarLogin() {
    mostrarAccesoPanel("login");
    limpiarPanel();
    if (typeof prepararBotonGoogle === "function") prepararBotonGoogle();
}

function limpiarPanel() {
    if (typeof cerrarDialogoActual === "function") cerrarDialogoActual();
    document.getElementById("ap-editor-logo")?.close?.("cancelar");
    if (_ventanasPanel.length) {
        _ventanasPanel.length = 0;
        aislarVentanaPanel();
    }
    document.getElementById("login-pass").value = "";
    pintarFichaPanel(null);
    _servicios = _extras = _prestadores = _serviciosDePrestadores = [];
    _servicioOriginal = _varianteOriginal = _extraOriginal = _prestadorOriginal = null;
    limpiarBloqueosPanel();
    _apGuardado = _apServidor = null;
    _apGuardando = _horGuardando = false;
    _apServicios = [];
    CAMPOS_AP.forEach(id => { document.getElementById(id).value = ""; });
    for (const tipo of ["logo", "portada"]) {
        _pintarImagen(tipo, null);
    }
    _horGuardado = _horServidor = null;
    _horEditando = _horPreseleccion = "";
    _horario = _propios = {};
    _dias = _general = [];
    _citasAgenda = _equipoLibre = _serviciosLibres = _srvCita = _prestCita = _extrasCita = [];
    _citasRecordatorios = _telefonosBloqueados = [];
    ++_recPeticion;
    ++_telefonosReq;
    for (const id of ["tel-bloq-numero", "tel-bloq-motivo"]) document.getElementById(id).value = "";
    ++_horasCitaReq;
    _citaMover = _porVerificarCita = null;
    document.getElementById("agenda-progreso").textContent = "";
    _contenidoAgenda = "";
    ++_agendaReq;
    ++_horasLibresReq;
    for (const id of ["servicios-lista", "prestadores-lista", "horarios-prestador", "horarios-semana",
                      "resumen-contenido", "agenda-prestador", "agenda-lista", "agenda-horas-libres", "onboarding-lista", "publicar-msg",
                      "rec-lista", "telefonos-lista"]) {
        document.getElementById(id).textContent = "";
    }
    document.getElementById("horarios-prestador").disabled = false;
    document.getElementById("onboarding-panel").hidden = true;
    document.querySelectorAll(".pantalla.activa, .modal-fondo.abierto").forEach(el => el.classList.remove("activa", "abierto"));
    delete document.body.dataset.pantalla;
}

function cerrarSesion(revocar = true) {
    let token = null;
    try { token = localStorage.getItem(TOKEN_KEY); } catch (e) {}
    const baja = typeof quitarAvisosDeEsteDispositivo === "function" && quitarAvisosDeEsteDispositivo(token);
    if (revocar && token) revocarSesion(token, originalFetch, baja);
    cerrarCachePanel();
    try { localStorage.removeItem(TOKEN_KEY); } catch (e) {}
    cerrarMenu();
    mostrarLogin();
}

async function iniciarSesion(evento) {
    evento.preventDefault();
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-pass").value;
    const msg = document.getElementById("login-msg");
    const boton = document.getElementById("btn-login");
    if (boton.disabled) return;
    msg.textContent = "";
    boton.disabled = true;
    try {
        const { res, datos } = await peticionJSON("/login", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password })
        }, originalFetch, email);
        if (res.status === 401) { msg.textContent = "Correo o contraseña incorrectos."; return; }
        if (!res.ok) { msg.textContent = "No se pudo iniciar sesión. Revisa los datos e intenta de nuevo."; return; }
        if (datos.rol !== "dueno") {
            msg.textContent = "Esta sección es solo para el dueño del negocio.";
            return;
        }
        document.getElementById("login-pass").value = "";
        localStorage.setItem(TOKEN_KEY, datos.access_token);
        await iniciarPanel();
    } catch (e) {
        msg.textContent = e.message;
    } finally {
        boton.disabled = false;
    }
}

function pintarSuscripcion(plan) {
    const aviso = document.getElementById("aviso-condiciones");
    if (aviso) {
        const version = plan?.condiciones_pendientes;
        aviso.hidden = !version;
        aviso.textContent = "";
        if (version) {
            const sesion = sesionCachePanel;
            const enlace = document.createElement("a");
            enlace.href = "/cuenta/condiciones-" + encodeURIComponent(version) + ".html";
            enlace.target = "_blank";
            enlace.rel = "noopener noreferrer";
            enlace.textContent = "Revisar condiciones " + version;
            const boton = document.createElement("button");
            boton.type = "button";
            boton.className = "btn btn-dark m-1";
            boton.textContent = "Acepto estas condiciones";
            boton.addEventListener("click", async () => {
                if (!cachePanelVigente(sesion)) return;
                boton.disabled = true;
                try {
                    await api("/yo/condiciones", "POST", { condiciones_version: version, confirma_condiciones: true });
                    if (!cachePanelVigente(sesion) || sesion.suscripcion !== plan) return;
                    plan.condiciones_pendientes = null;
                    aviso.hidden = true;
                } catch {
                    if (cachePanelVigente(sesion)) aviso.textContent = "Recarga para comprobar si se registró tu aceptación.";
                }
            });
            aviso.append("Antes de renovar, revisa los cambios. ", enlace, " ", boton);
        }
    }
    for (const id of ["detalle-plan", "aviso-suscripcion"]) {
        const caja = document.getElementById(id);
        if (!caja) continue;
        caja.hidden = !plan || (id === "aviso-suscripcion" && !plan.avisar);
        caja.textContent = "";
        if (caja.hidden) continue;
        const tipo = { prueba: "Prueba", cortesia: "Cortesía", pagado: "Plan" }[plan.plan] || "Plan";
        const estado = plan.dias < 0 ? "Venció" : plan.dias === 0 ? "Vence hoy" : "Vence";
        const fecha = plan.vence_el ? estado + " el " + plan.vence_el.split("-").reverse().join("/") + ". " : "";
        const cambios = plan.cambios.map(c => c.nivel + " desde el " + c.fecha.split("-").reverse().join("/") + ". ").join("");
        caja.textContent = tipo + " " + plan.nivel + " · Cupo de " + plan.cupo + ". " + fecha + "Hora del centro. " + cambios +
            "Renovar " + plan.renovar + " por $" + plan.mensualidad + " MXN al mes. ";
        const enlace = document.createElement("a");
        if (!/^52[0-9]{10}$/.test(plan.whatsapp_ventas)) continue;
        enlace.href = "https://wa.me/" + plan.whatsapp_ventas + "?text=" + encodeURIComponent("Hola, quiero renovar Agenda Ya.");
        enlace.target = "_blank";
        enlace.rel = "noopener noreferrer";
        enlace.className = "btn btn-dark my-1";
        enlace.textContent = "Renovar por WhatsApp";
        caja.append(enlace);
    }
}

function pintarFichaPanel(yo) {
    pintarSuscripcion(yo && sesionCachePanel?.suscripcion);
    const zona = yo && sesionCachePanel?.zona;
    const etiqueta = document.getElementById("zona-agenda");
    const abreviada = {
        "America/Tijuana": "Tijuana", "America/Matamoros": "Matamoros",
        "America/Ciudad_Juarez": "Juárez", "America/Ojinaga": "Ojinaga",
    };
    etiqueta.title = zona ? ZONAS_MX[zona] : "";
    etiqueta.textContent = zona ? "Hora · " + (abreviada[zona] || etiqueta.title.split(" · ")[0]) : "";
    document.body.classList.toggle("plan-vencido", !!yo && sesionCachePanel?.planVencido === true);
    document.getElementById("nombre-negocio").textContent = yo?.nombre_negocio || "Agenda Ya";
    document.title = yo?.nombre_negocio ? `${yo.nombre_negocio} · Agenda Ya` : "Agenda Ya";
    if (!document.getElementById("pantalla-arranque").classList.contains("oculto")) logoArranquePanel(yo);
    ponerLogoNegocio(yo?.logo_url, yo?.slug);
    ponerNegocioEnDireccion(yo?.slug);
    if (!yo || document.body.dataset.pantalla === "enlace") abrirEnlace(yo);
}

async function iniciarPanel(reintento = false) {
    mostrarAccesoPanel("arranque");
    let sesion;
    try {
        const token = localStorage.getItem(TOKEN_KEY);
        if (!token || datosTokenPanel(token)?.rol !== "dueno") {
            cerrarCachePanel();
            mostrarLogin();
            return;
        }
        const anterior = sesionCachePanel;
        if (reintento && (anterior?.renovacionPendiente === token ||
            anterior?.token !== token && esRenovacionPanel(anterior, token))) {
            return validarRenovacionPanel(anterior, token);
        }
        if (anterior && anterior.token !== token) limpiarPanel();
        sesion = iniciarCachePanel(token);
        pintarFichaPanel(fichaPanel() || fichaGuardadaPanel(sesion));
        // peticionJSON aborta la lectura de /yo a los 20 s, incluido el cuerpo.
        const yo = await leerCachePanel("/yo", { forzar: true });
        if (!cachePanelVigente(sesion)) return;
        pintarFichaPanel(yo);
        if (!sesion.planVencido && typeof sincronizarAvisos === "function") sincronizarAvisos();
        const pantalla = localStorage.getItem("citas_pantalla");
        const destino = !sesion.planVencido && Object.hasOwn(PANTALLAS, pantalla) ? pantalla : "agenda";
        // La pantalla se prepara detrás del arranque. Una respuesta 401 puede haber abierto el login.
        sesion.arrancando = true;
        try {
            await irA(destino, true);
        } finally {
            sesion.arrancando = false;
        }
        if (cachePanelVigente(sesion) && !sesion.renovacionPendiente &&
            !document.getElementById("pantalla-arranque").classList.contains("oculto")) mostrarAccesoPanel();
    } catch (e) {
        // Un 401 ya descartó la sesión y abrió el login. No taparlo con Reintentar.
        if (sesion && sesion !== sesionCachePanel) return;
        mostrarErrorArranque(e);
    }
}

function mostrarErrorArranque(e) {
    document.getElementById("error-msg").textContent = e.message;
    mostrarAccesoPanel("error");
}

function reintentarPanel() {
    return iniciarPanel(true);
}

// En producción la barra de direcciones muestra /nombre-del-negocio.
// En local o por la red local no se toca: ahí no existe la Function de Cloudflare.
function ponerNegocioEnDireccion(slug) {
    const h = window.location.hostname;
    if (h !== "agenda.sancodex.com") return;
    const ruta = slug ? `/${encodeURIComponent(slug)}` : "/negocio";
    if (window.location.pathname !== ruta) history.replaceState(null, "", ruta + window.location.search + window.location.hash);
}

// ───────── Menú y pantallas ─────────
function _marcarMenu(abierto) {
    document.getElementById("nav-mas").setAttribute("aria-expanded", abierto ? "true" : "false");
    if (abierto) document.getElementById("menu-panel").focus();
}
function toggleMenu() { _marcarMenu(document.getElementById("menu-lateral").classList.toggle("abierto")); }
function cerrarMenu() {
    const menu = document.getElementById("menu-lateral");
    const volverAlBoton = menu.classList.contains("abierto") && menu.contains(document.activeElement);
    menu.classList.remove("abierto");
    _marcarMenu(false);
    if (volverAlBoton) document.getElementById("nav-mas").focus();
}

// pantalla -> [título, función de su archivo que la carga]
const PANTALLAS = {
    agenda:         ["Agenda", "abrirAgenda"],
    resumen:        ["Resumen", "cargarResumen"],
    recordatorios:  ["Recordatorios", "abrirRecordatorios"],
    servicios:      ["Servicios", "cargarServicios"],
    prestadores:    ["Mi equipo", "cargarPrestadores"],
    horarios:       ["Horarios", "abrirHorarios"],
    bloqueos:       ["Días libres", "abrirBloqueos"],
    telefonos:      ["Números bloqueados", "abrirTelefonos"],
    apariencia:     ["Apariencia", "abrirApariencia"],
    enlace:         ["Mi enlace", "abrirEnlace"],
};

async function irA(nombre, inicio = false) {
    const [titulo, cargador] = PANTALLAS[nombre];
    const anterior = document.body.dataset.pantalla;
    if (anterior !== nombre && anterior === "apariencia" && hayCambiosApariencia()) {
        const vigente = contextoDialogo(() => [_apServidor, _apGuardado, _firmaFormularioAp()]);
        if (!await pedirDecision({ titulo: "Cambios sin guardar en Apariencia", accion: "Salir sin guardar",
            mensaje: "Si sales, perderás los cambios que hiciste.", peligro: true, vigente }) || !vigente()) return false;
        _pintarFormularioAp(_apServidor);
    }
    if (anterior !== nombre && anterior === "horarios" && hayCambiosHorarios()) {
        const vigente = contextoDialogo(() => [_horEditando, _horGuardado, _firmaHorario()]);
        if (!await pedirDecision({ titulo: "Cambios sin guardar en Horarios", accion: "Salir sin guardar",
            mensaje: "Si sales, perderás los cambios que hiciste.", peligro: true, vigente }) || !vigente()) return false;
        _horGuardado = _horServidor = null;
    }
    document.querySelectorAll(".pantalla").forEach(p => p.classList.remove("activa"));
    document.getElementById("pantalla-" + nombre).classList.add("activa");
    document.querySelectorAll(".menu-item").forEach(b => {
        b.classList.remove("activo");
        b.removeAttribute("aria-current");
    });
    const botonMenu = document.getElementById("menu-" + nombre);
    if (botonMenu) {
        botonMenu.classList.add("activo");
        botonMenu.setAttribute("aria-current", "page");
    }
    document.querySelectorAll(".menu-seccion").forEach(seccion => {
        seccion.open = !!(botonMenu && seccion.contains(botonMenu));
    });
    document.getElementById("titulo-pantalla").textContent = titulo;
    document.body.dataset.pantalla = nombre;   // el CSS ensancha algunas pantallas en computadora
    document.querySelectorAll("#barra-inferior button").forEach(b => b.classList.remove("activo"));
    const enBarra = ["agenda", "recordatorios"].includes(nombre) ? nombre : "mas";   // lo demás vive en «Más»
    document.getElementById("nav-" + enBarra).classList.add("activo");
    try { localStorage.setItem("citas_pantalla", nombre); } catch (e) {}
    cerrarMenu();
    window.scrollTo(0, 0);
    if (typeof window[cargador] === "function") {
        const carga = window[cargador]();
        // Mi enlace ya tiene la dirección de /yo. Su QR se genera en segundo plano.
        if (inicio && nombre !== "enlace") await carga;
    }
    return true;
}

// ───────── Cambiar contraseña ─────────
function abrirCambiarPassword() {
    cerrarMenu();
    ["pwd-actual", "pwd-nueva", "pwd-repetir"].forEach(id => document.getElementById(id).value = "");
    document.getElementById("pwd-msg").textContent = "";
    document.getElementById("btn-guardar-pwd").disabled = false;
    abrirModal("modal-pwd");
}

async function guardarCambiarPassword() {
    const actual = document.getElementById("pwd-actual").value;
    const nueva = document.getElementById("pwd-nueva").value;
    const repetir = document.getElementById("pwd-repetir").value;
    const msg = document.getElementById("pwd-msg");
    const boton = document.getElementById("btn-guardar-pwd");
    msg.textContent = "";

    if (!actual || !nueva || !repetir) { msg.textContent = "Completa los tres campos."; return; }
    if (nueva.length < 8) { msg.textContent = "La contraseña nueva debe tener al menos 8 caracteres."; return; }
    if (new TextEncoder().encode(nueva).length > 72) {
        msg.textContent = "La contraseña supera 72 bytes. Los acentos y emojis ocupan más de un byte.";
        return;
    }
    if (nueva !== repetir) { msg.textContent = "Las contraseñas nuevas no coinciden."; return; }

    boton.disabled = true;
    const sesion = sesionCachePanel;
    const ventana = _ventanasPanel.at(-1);
    try {
        const datos = await api("/yo/password", "PUT", { password_actual: actual, password_nueva: nueva });
        if (!cachePanelVigente(sesion)) return;
        if (datos.access_token) {
            localStorage.setItem(TOKEN_KEY, datos.access_token);
            sesion.token = datos.access_token;
        }
        if (_ventanasPanel.includes(ventana)) cerrarModal("modal-pwd");
        mostrarToast("Contraseña actualizada");
        if (typeof sincronizarAvisos === "function") sincronizarAvisos();   // el servidor borró los avisos: este celular se vuelve a registrar
    } catch (e) {
        if (!cachePanelVigente(sesion)) return;
        if (!_ventanasPanel.includes(ventana)) return mostrarToast(e.message, true);
        msg.textContent = e.message;
        boton.disabled = false;
    }
}

// ───────── Arranque ─────────
document.addEventListener("DOMContentLoaded", () => {
    if (document.getElementById("pantalla-arranque").classList.contains("oculto")) return;
    window.addEventListener("storage", sincronizarSesionEntrePestanas);
    iniciarPanel();
});
