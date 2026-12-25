const API_URL = window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost"
    ? "http://127.0.0.1:8000"
    : /^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)/.test(window.location.hostname)
        ? `http://${window.location.hostname}:8000`
        : "https://agenda-ya-api-epsh.onrender.com";

const TOKEN_KEY = "citas_token";

// Dirección pública de un negocio: /elfilo en producción, cita.html?n=elfilo al probar en local o por la red local.
function urlDeNegocio(slug) {
    const h = window.location.hostname;
    const local = h === "127.0.0.1" || h === "localhost" || /^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)/.test(h);
    return local
        ? new URL(`cita.html?n=${encodeURIComponent(slug)}`, window.location.href).href
        : `https://citas.sancodex.com/${encodeURIComponent(slug)}`;
}

// Solo las rutas privadas del panel reciben el JWT. Un 401 anterior no debe cerrar una sesión nueva.
const originalFetch = window.fetch;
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
    return datos;
}