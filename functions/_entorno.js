// Solo estos dos orígenes pueden elegir la API de producción.
const PRODUCCION = ["https://agenda.sancodex.com", "https://citas.sancodex.com"];
const API_REAL = "https://agenda-ya-api-epsh.onrender.com";

export function apiDeEntorno(origen, env) {
    if (PRODUCCION.includes(origen)) return API_REAL;
    if (!origen.startsWith("https://") || origen !== env.PREVIEW_ORIGIN) return null;
    try {
        const api = new URL(env.API_URL);
        if (api.protocol !== "https:" || api.origin !== env.API_URL || api.hostname.endsWith(".")
            || api.hostname === new URL(API_REAL).hostname || PRODUCCION.includes(api.origin) || api.origin === origen) return null;
        return api.origin;
    } catch {
        return null;
    }
}

export function sinEntorno() {
    return new Response("Entorno de Agenda Ya sin configurar", {
        status: 403, headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" }
    });
}
