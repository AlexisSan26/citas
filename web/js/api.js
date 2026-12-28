const TOKEN_KEY = "citas_token";

// Dirección pública de un negocio: /elfilo en producción, cita.html?n=elfilo al probar en local o por la red local.
function urlDeNegocio(slug) {
    const h = window.location.hostname;
    const local = !["agenda.sancodex.com", "citas.sancodex.com"].includes(h);
    return local
        ? new URL(`cita.html?n=${encodeURIComponent(slug)}`, window.location.href).href
        : `https://citas.sancodex.com/${encodeURIComponent(slug)}`;
}

// Solo las rutas privadas del panel reciben el JWT. Un 401 anterior no debe cerrar una sesión nueva.
const fetchNativo = window.fetch;
const originalFetch = (url, opciones) => fetchNativo.call(window, url, { ...opciones, redirect: "error" });
window.fetch = async (url, options = {}) => {
    const destino = typeof url === "string" ? new URL(url, window.location.href) : null;
    const privada = destino && destino.origin === API_URL && !destino.username && !destino.password
        && /^\/(panel|yo)(\/|$)/.test(destino.pathname);
    const token = privada && localStorage.getItem(TOKEN_KEY);
    if (token) {
        const headers = new Headers(options.headers);
        headers.set("Authorization", `Bearer ${token}`);
        options = { ...options, headers };
    }
    const res = await originalFetch(url, options);
    if (res.status === 401 && token && token === localStorage.getItem(TOKEN_KEY)) {
        if (typeof cerrarSesion === "function") cerrarSesion(false);
        throw new Error("Sesión expirada");
    }
    return res;
};

// Atajo para el panel: devuelve el JSON o lanza un Error con el mensaje del servidor.
async function api(ruta, metodo = "GET", cuerpo = null) {
    const sesionInicial = localStorage.getItem(TOKEN_KEY);
    const opciones = { method: metodo };
    if (cuerpo !== null) {
        opciones.headers = { "Content-Type": "application/json" };
        opciones.body = JSON.stringify(cuerpo);
    }
    let res;
    try {
        res = await fetch(`${API_URL}${ruta}`, opciones);
    } catch (e) {
        if (e.message === "Sesión expirada") throw e;
        throw new Error("Sin conexión con el servidor");
    }
    const datos = await res.json().catch(() => ({}));
    if (res.status === 409 && datos.detail?.codigo === "CONFIRMAR_RETIRO" && metodo === "PUT") {
        return confirmarRetiro(ruta, cuerpo, datos.detail, sesionInicial);
    }
    if (!res.ok) {
        // El error lleva el código HTTP (e.status) para distinguir una caída del servidor (502/503) de otros fallos
        const fallo = mensaje => Object.assign(new Error(mensaje), { status: res.status });
        if (res.status === 429) throw fallo("Demasiados intentos. Espera un minuto.");
        // 422 trae una lista de errores; los demás traen un texto en "detail"
        const detalle = Array.isArray(datos.detail)
            ? datos.detail.map(d => d.msg).join(". ")
            : datos.detail;
        throw fallo(detalle || "Algo salió mal");
    }
    if (ruta.startsWith("/panel/agenda?") && Array.isArray(datos)) {
        datos.picoReservas = Number(res.headers?.get("X-Volumen-Reservas")) || 0;
    }
    return datos;
}