// Solo lo que cambia poco se guarda. La ficha pública es lo único persistente.
const PREFIJO_FICHA_PANEL = "citas_ficha:";
const EDAD_CACHE_PANEL = 60_000;
const CATALOGO_PANEL = ["/panel/prestadores", "/panel/servicios", "/panel/servicios/extras"];
const RUTA_HORARIOS_PANEL = /^\/panel\/prestadores\/\d+\/horarios$/;
let sesionCachePanel = null;

function datosTokenPanel(token) {
    try {
        return JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    } catch (e) { return null; }
}

function usuarioCachePanel(token) {
    const id = datosTokenPanel(token)?.id_usuario;
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function borrarFichasPanel(excepto = null) {
    try {
        for (let i = localStorage.length - 1; i >= 0; i--) {
            const clave = localStorage.key(i);
            if (clave?.startsWith(PREFIJO_FICHA_PANEL) && clave !== excepto) localStorage.removeItem(clave);
        }
    } catch (e) {}  // El panel también funciona si el navegador bloquea el almacenamiento.
}

function iniciarCachePanel(token) {
    if (sesionCachePanel?.token === token) return sesionCachePanel;
    const usuario = usuarioCachePanel(token);
    const clave = usuario === null ? null : PREFIJO_FICHA_PANEL + usuario;
    borrarFichasPanel(clave);
    sesionCachePanel = { token, clave, datos: new Map(), ficha: null, onboarding: null };
    return sesionCachePanel;
}

function cerrarCachePanel() {
    sesionCachePanel = null;
    borrarFichasPanel();
}

function cachePanelVigente(sesion) {
    return !!sesion && sesion === sesionCachePanel && sesion.token === localStorage.getItem(TOKEN_KEY);
}

function fichaPanel() {
    return cachePanelVigente(sesionCachePanel) ? sesionCachePanel.ficha : null;
}

function proyectarFichaPanel(datos) {
    return {
        nombre_negocio: typeof datos.nombre_negocio === "string" ? datos.nombre_negocio : "",
        slug: typeof datos.slug === "string" ? datos.slug : "",
        logo_url: typeof datos.logo_url === "string" ? datos.logo_url : null,
    };
}

function fichaGuardadaPanel(sesion) {
    if (!cachePanelVigente(sesion)) return null;
    return leerFichaLocal(sesion.token);
}

function leerFichaLocal(token) {
    const usuario = usuarioCachePanel(token);
    if (!usuario) return null;
    try {
        const datos = JSON.parse(localStorage.getItem(PREFIJO_FICHA_PANEL + usuario));
        if (!datos || datos.id_negocio !== datosTokenPanel(token).id_negocio) return null;
        return proyectarFichaPanel(datos);
    } catch (e) { return null; }
}

// Solo el logo de la ficha de esta cuenta, servido por la API de este entorno.
function logoArranquePanel(ficha) {
    const img = document.getElementById("logo-arranque");
    const defecto = "icons/icon-192-v2.png";
    const valido = typeof API_URL === "string" && typeof ficha?.logo_url === "string" && /^[a-z0-9-]+$/i.test(ficha?.slug || "") &&
        /^\/publico\/[a-z0-9-]+\/imagen\/logo(?:\?v=[a-z0-9-]+)?$/i.test(ficha.logo_url) &&
        ficha.logo_url.split("/")[2] === ficha.slug;
    const src = valido ? API_URL + ficha.logo_url : defecto;
    if (img.getAttribute("src") === src) return;
    img.hidden = true;
    img.alt = valido ? ficha.nombre_negocio : "Agenda Ya";
    img.onload = () => { img.hidden = false; };
    img.onerror = () => { if (valido) logoArranquePanel(null); };
    img.src = src;
}

// Se ejecuta bajo el respaldo de arranque, antes de cargar los demás apartados.
if (typeof document !== "undefined" && document.getElementById("logo-arranque")) {
    let token;
    try { token = localStorage.getItem(TOKEN_KEY); } catch {}
    logoArranquePanel(datosTokenPanel(token)?.rol === "dueno" ? leerFichaLocal(token) : null);
}

function guardarFichaPanel(sesion, datos) {
    if (!cachePanelVigente(sesion)) return;
    sesion.ficha = proyectarFichaPanel(datos);
    if (!sesion.clave) return;
    const id_negocio = datosTokenPanel(sesion.token)?.id_negocio;
    try { localStorage.setItem(sesion.clave, JSON.stringify({ ...sesion.ficha, id_negocio })); } catch (e) {}
}

function datoCachePanel(ruta) {
    return cachePanelVigente(sesionCachePanel) ? sesionCachePanel.datos.get(ruta)?.valor : undefined;
}

function pintarCachePanel(rutas, pintar) {
    const datos = rutas.map(datoCachePanel);
    if (datos.includes(undefined)) return false;
    pintar(...datos);
    return true;
}

function leerCachePanel(ruta, { forzar = false } = {}) {
    if (!CATALOGO_PANEL.includes(ruta) && ruta !== "/panel/apariencia" && !RUTA_HORARIOS_PANEL.test(ruta) && ruta !== "/yo") {
        return api(ruta);
    }
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return Promise.reject(new Error("Sesión expirada"));
    let entrada = sesion.datos.get(ruta);
    if (!entrada) {
        entrada = {};
        sesion.datos.set(ruta, entrada);
    }
    if (entrada.peticion) return entrada.peticion;
    if (!forzar && entrada.valor !== undefined && Date.now() - entrada.fecha <= EDAD_CACHE_PANEL) {
        return Promise.resolve(entrada.valor);
    }
    entrada.peticion = api(ruta).then(datos => {
        if (!cachePanelVigente(sesion)) throw new Error("Sesión expirada");
        // Un cambio guardado mientras esperábamos invalida también esta respuesta.
        if (sesion.datos.get(ruta) !== entrada) return leerCachePanel(ruta);
        if (ruta === "/yo") {
            sesion.planVencido = datos.plan_vencido === true;
            sesion.suscripcion = datos.suscripcion;
            sesion.zona = datos.zona_horaria || "America/Mexico_City";
            sesion.borrador = datos.publicado === false;
            sesion.maxDiasAdelante = datos.max_dias_adelante;
            guardarFichaPanel(sesion, datos);
            return sesion.ficha;
        }
        if (sesion.onboarding === true && entrada.valor !== undefined &&
            JSON.stringify(entrada.valor) !== JSON.stringify(datos)) sesion.onboarding = null;
        entrada.valor = datos;
        entrada.fecha = Date.now();
        return datos;
    }).finally(() => { delete entrada.peticion; });
    return entrada.peticion;
}

async function leerVariosCachePanel(rutas) {
    const sesion = sesionCachePanel;
    while (cachePanelVigente(sesion)) {
        const datos = await Promise.all(rutas.map(ruta => leerCachePanel(ruta)));
        if (cachePanelVigente(sesion) && rutas.every((ruta, i) => datoCachePanel(ruta) === datos[i])) return datos;
    }
    throw new Error("Sesión expirada");
}

async function refrescarAntesDeGuardarPanel(ruta, sesion) {
    // El guardado requiere una lectura iniciada después de la acción del dueño.
    const pendiente = sesion?.datos.get(ruta)?.peticion;
    if (pendiente) await pendiente.catch(() => {});
    if (!cachePanelVigente(sesion)) throw new Error("Sesión expirada");
    const datos = await leerCachePanel(ruta, { forzar: true });
    if (!cachePanelVigente(sesion)) throw new Error("Sesión expirada");
    return datos;
}

async function registroActualPanel(ruta, id, sesion) {
    const registros = await refrescarAntesDeGuardarPanel(ruta, sesion);
    const registro = registros.find(r => r.id === id);
    if (!registro) throw new Error("Este registro ya no está disponible. Actualiza la lista.");
    return registro;
}

async function datosEdicionPanel(ruta, original, borrador, sesion) {
    const actual = await registroActualPanel(ruta, original.id, sesion);
    const datos = {};
    // Conserva los campos editados en otro dispositivo que el dueño no tocó en este formulario.
    for (const campo of Object.keys(borrador)) {
        const inicial = JSON.stringify(original[campo]);
        const local = JSON.stringify(borrador[campo]);
        const remoto = JSON.stringify(actual[campo]);
        if (local !== inicial && remoto !== inicial && local !== remoto) {
            throw new Error("Este registro cambió en otro dispositivo. Conserva tu borrador y vuelve a abrir la edición para revisar la versión actual.");
        }
        datos[campo] = local === inicial ? actual[campo] : borrador[campo];
    }
    return datos;
}

async function guardarCambioPanel(ruta, enviar) {
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) throw new Error("Sesión expirada");
    const resultado = await enviar();
    if (sesion !== sesionCachePanel) throw new Error("Sesión expirada");
    sesion.onboarding = null;
    if (ruta === "/panel/apariencia" || ruta.startsWith("/panel/imagen/")) {
        sesion.datos.delete("/panel/apariencia");
        sesion.datos.delete("/yo");
    } else if (RUTA_HORARIOS_PANEL.test(ruta)) {
        sesion.datos.delete(ruta);
        sesion.datos.delete("/panel/prestadores");
    } else {
        CATALOGO_PANEL.forEach(dato => sesion.datos.delete(dato));
        for (const dato of sesion.datos.keys()) {
            if (RUTA_HORARIOS_PANEL.test(dato) && ruta.startsWith("/panel/prestadores")) {
                sesion.datos.delete(dato);
            }
        }
    }
    // El servidor pudo confirmar mientras el evento de renovación esperaba en esta pestaña.
    if (!cachePanelVigente(sesion)) throw new Error("Sesión expirada");
    return resultado;
}

function escribirPanel(ruta, metodo, datos) {
    return guardarCambioPanel(ruta, () => api(ruta, metodo, datos));
}
