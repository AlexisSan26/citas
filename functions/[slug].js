import { protegerRespuestaHtml } from "./_security-headers.js";

// Cloudflare Pages Function: dirección corta por negocio.
//   /elfilo  ->  sirve la página de citas (web/cita.html) sin cambiar la URL.
// Todo lo demás (/panel, /cita, /index, /css, /js, archivos con punto) se sirve normal.
// La lista RESERVADOS debe coincidir con SLUGS_RESERVADOS en web/js/cita.js.

const RESERVADOS = ["panel", "negocio", "cita", "index", "admin", "api", "css", "js", "static", "assets", "privacidad"];

// Vista previa al compartir el enlace: WhatsApp y las redes leen el HTML sin ejecutar JavaScript,
// así que a ellos se les entrega la página ya con el nombre y el logo del negocio.
const API_URL = "https://agenda-ya-api-epsh.onrender.com";
const LECTORES_DE_ENLACES = /whatsapp|facebookexternalhit|facebot|twitterbot|telegrambot|slackbot|discordbot|linkedinbot/i;

function esc(texto) {
    return String(texto).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function urlImagenNegocio(valor, api) {
    if (typeof valor !== "string" || !valor || valor.trim() !== valor) return null;
    try {
        const base = new URL(api);
        const imagen = new URL(valor, base);
        if (imagen.origin !== base.origin || imagen.protocol !== base.protocol
            || imagen.username || imagen.password || imagen.hash
            || !new RegExp("^/publico/[a-z0-9-]+/imagen/(logo|portada)$", "i").test(imagen.pathname)) {
            return null;
        }
        return imagen.href;
    } catch {
        return null;
    }
}

async function conVistaPrevia(respuesta, api, slug, origen) {
    let negocio;
    try {
        // Si el servidor está dormido no se espera de más: sale el enlace sin vista previa.
        const r = await fetch(`${api}/publico/${encodeURIComponent(slug)}`, { signal: AbortSignal.timeout(8000) });
        if (!r.ok) return respuesta;   // negocio que no existe, desactivado o vencido
        negocio = await r.json();
    } catch (e) {
        return respuesta;
    }

    const imagen = urlImagenNegocio(negocio.logo_url, api)
        || urlImagenNegocio(negocio.portada_url, api);
    const datos = {
        "og:type": "website",
        "og:title": negocio.nombre,
        "og:description": negocio.mensaje_bienvenida || "Agenda tu cita en línea",
        "og:url": `${origen}/${encodeURIComponent(slug)}`,   // sin ?t=: el enlace de la cita no se repite aquí
        "og:image": imagen || `${origen}/icons/icon-512-v2.png`,
    };
    const etiquetas = Object.entries(datos)
        .map(([nombre, valor]) => `<meta property="${nombre}" content="${esc(valor)}">`).join("");

    return new HTMLRewriter()
        .on("title", { element(t) { t.setInnerContent(negocio.nombre); } })
        .on("head", { element(head) { head.append(etiquetas, { html: true }); } })
        .transform(respuesta);
}

export async function onRequest(context) {
    const { request, env, params } = context;
    const slug = String(params.slug || "").toLowerCase();
    const url = new URL(request.url);

    // Archivos (cita.html, favicon.ico...) y nombres reservados: contenido estático normal.
    if (slug.includes(".") || RESERVADOS.includes(slug)) return context.next();

    // /elfilo/ -> /elfilo (con diagonal final se romperían las rutas relativas de css/ y js/).
    // 302 y no 301: el navegador no la guarda para siempre si algún día hay que cambiarla.
    if (url.pathname.endsWith("/")) {
        return Response.redirect(`${url.origin}/${encodeURIComponent(slug)}${url.search}`, 302);
    }

    // Se pide /cita (sin .html) para que Pages no responda con una redirección.
    let respuesta = await env.ASSETS.fetch(new Request(new URL("/cita", url.origin), request));
    // Por si Pages aun así contesta con una redirección, se sigue una vez (sin cambiar la URL del cliente).
    if (respuesta.status >= 300 && respuesta.status < 400 && respuesta.headers.get("Location")) {
        respuesta = await env.ASSETS.fetch(new Request(new URL(respuesta.headers.get("Location"), url.origin), request));
    }
    if (!LECTORES_DE_ENLACES.test(request.headers.get("User-Agent") || "")) {
        return protegerRespuestaHtml(respuesta);
    }
    respuesta = await conVistaPrevia(respuesta, env.API_URL || API_URL, slug, url.origin);
    return protegerRespuestaHtml(respuesta);
}