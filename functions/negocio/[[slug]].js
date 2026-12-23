import { protegerRespuestaHtml } from "../_security-headers.js";

// Cloudflare Pages Function: panel del dueño.
//   /negocio         ->  login
//   /negocio/elfilo  ->  panel, con el nombre del negocio en la dirección
// En los dos casos sirve web/panel.html sin cambiar la URL.

const API_URL = "https://agenda-ya-api-epsh.onrender.com";

// /negocio/elfilo/manifest.webmanifest -> datos de la app instalada con el nombre y el logo del negocio
async function manifiesto(env, url, slug) {
    const generico = () => env.ASSETS.fetch(new URL("/manifest.webmanifest", url.origin));
    const api = env.API_URL || API_URL;
    let negocio;
    try {
        const r = await fetch(`${api}/publico/${encodeURIComponent(slug)}`, { signal: AbortSignal.timeout(8000) });
        if (!r.ok) return generico();
        negocio = await r.json();
    } catch (e) {
        return generico();
    }
    if (!(negocio.logo_url || "").startsWith("/publico/")) return generico();

    const version = new URL(negocio.logo_url, api).search;   // ?v= cambia al subir otro logo
    const icono = (lado, maskable) => ({
        src: `${api}/publico/${encodeURIComponent(slug)}/icono/${lado}${version}${maskable ? "&maskable=true" : ""}`,
        sizes: `${lado}x${lado}`, type: "image/png", purpose: maskable ? "maskable" : "any",
    });
    return new Response(JSON.stringify({
        id: `/negocio/${slug}`, name: negocio.nombre, short_name: negocio.nombre,
        description: "Panel del dueño: las citas de tu negocio",
        start_url: `/negocio/${slug}`, scope: "/", display: "standalone", orientation: "portrait",
        background_color: "#10243f", theme_color: "#10243f", lang: "es-MX",
        icons: [icono(192), icono(512), icono(512, true)],
    }), { headers: { "Content-Type": "application/manifest+json" } });
}

export async function onRequest(context) {
    const { request, env } = context;
    const url = new URL(request.url);

    const app = url.pathname.match(/^\/negocio\/([a-z0-9-]+)\/manifest\.webmanifest$/);
    if (app) return manifiesto(env, url, app[1]);

    // /negocio/elfilo/ -> /negocio/elfilo
    if (url.pathname.endsWith("/")) {
        return Response.redirect(`${url.origin}${url.pathname.replace(/\/+$/, "")}${url.search}`, 302);
    }

    let respuesta = await env.ASSETS.fetch(new Request(new URL("/panel", url.origin), request));
    if (respuesta.status >= 300 && respuesta.status < 400 && respuesta.headers.get("Location")) {
        respuesta = await env.ASSETS.fetch(new Request(new URL(respuesta.headers.get("Location"), url.origin), request));
    }

    // panel.html usa rutas relativas (css/, js/): <base> hace que se busquen desde la raíz del sitio.
    respuesta = new HTMLRewriter()
        .on("head", { element(head) { head.prepend('<base href="/">', { html: true }); } })
        .transform(respuesta);
    return protegerRespuestaHtml(respuesta);
}