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
        throw Object.assign(new Error("Sesión expirada"), { status: 401 });
    }
    return res;
};

// Atajo para el panel: devuelve el JSON o lanza un Error con el mensaje del servidor.
async function api(ruta, metodo = "GET", cuerpo = null) {
    const retiro = metodo === "PUT" && /\/(servicios|prestadores)\//.test(ruta) ? contextoRetiro(ruta) : null;
    const sesionInicial = localStorage.getItem(TOKEN_KEY);
    const opciones = { method: metodo };
    if (cuerpo !== null) {
        opciones.headers = { "Content-Type": "application/json" };
        opciones.body = JSON.stringify(cuerpo);
    }
    const { res, datos } = await peticionJSON(ruta, opciones);
    if (res.status === 409 && datos.detail?.codigo === "CONFIRMAR_ZONA") {
        throw Object.assign(new Error("Confirma el cambio de zona."), { cambioZona: datos.detail });
    }
    if (res.status === 409 && datos.detail?.codigo === "CONFIRMAR_RETIRO" && metodo === "PUT") {
        return await confirmarRetiro(ruta, cuerpo, datos.detail, sesionInicial, retiro);
    }
    if (!res.ok) {
        // El error lleva el código HTTP (e.status) para distinguir una caída del servidor (502/503) de otros fallos
        const fallo = mensaje => Object.assign(new Error(mensaje), { status: res.status });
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
// Dos recursos locales que solo se usan al abrir sus pantallas.
const bibliotecasPanel = new Map();
function cargarBibliotecaPanel(nombre) {
    const ruta = { color: "vendor/coloris-0.25.0/coloris.min.js", qr: "vendor/qrcodejs-1.0.0/qrcode.min.js" }[nombre];
    if (!bibliotecasPanel.has(nombre)) {
        bibliotecasPanel.set(nombre, new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = ruta;
            script.onload = resolve;
            script.onerror = () => {
                bibliotecasPanel.delete(nombre);
                script.remove();
                reject(new Error("No se pudo cargar la biblioteca."));
            };
            document.head.append(script);
        }));
    }
    return bibliotecasPanel.get(nombre);
}
