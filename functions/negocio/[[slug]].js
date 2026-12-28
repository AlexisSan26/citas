import { apiDeEntorno, sinEntorno } from "../_entorno.js";
import { protegerRespuestaHtml } from "../_security-headers.js";

// Solo el login. No dejar que el fallback de Pages sirva el inicio en rutas retiradas.
export function onRequest(context) {
    const url = new URL(context.request.url);
    if (!apiDeEntorno(url.origin, context.env)) return sinEntorno();
    if (!/^\/negocio\/?$/.test(url.pathname)) return new Response("No encontrado", { status: 404 });
    if (url.hostname === "citas.sancodex.com" || url.pathname.endsWith("/")) {
        const origen = url.hostname === "citas.sancodex.com" ? "https://agenda.sancodex.com" : url.origin;
        return Response.redirect(origen + "/negocio" + url.search, 302);
    }
    return servirPanel(context);
}

export async function servirPanel({ request, env }) {
    const url = new URL(request.url);
    let respuesta = await env.ASSETS.fetch(new Request(new URL("/panel", url.origin), request));
    if (respuesta.status >= 300 && respuesta.status < 400 && respuesta.headers.get("Location")) {
        respuesta = await env.ASSETS.fetch(new Request(new URL(respuesta.headers.get("Location"), url.origin), request));
    }

    return protegerRespuestaHtml(respuesta, true);
}
