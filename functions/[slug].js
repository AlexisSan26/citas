import { apiDeEntorno, sinEntorno } from "./_entorno.js";
import { protegerRespuestaHtml } from "./_security-headers.js";
import { onRequest as login, servirPanel } from "./negocio/[[slug]].js";

// El mismo slug identifica el panel en agenda y la reserva en citas.
// La lista RESERVADOS debe coincidir con SLUGS_RESERVADOS en web/js/cita.js.

export const RESERVADOS = ["panel", "negocio", "cita", "index", "admin", "api", "css", "js", "static", "assets", "privacidad",
    "cuenta", "vendor", "icons", "www", "agenda", "citas", "caja", "paginas", "mail", "app"];

// Vista previa al compartir el enlace: WhatsApp y las redes leen el HTML sin ejecutar JavaScript,
// así que a ellos se les entrega la página ya con el nombre y el logo del negocio.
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
        const r = await fetch(`${api}/publico/${encodeURIComponent(slug)}`, { signal: AbortSignal.timeout(8000), redirect: "manual" });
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
    const api = apiDeEntorno(url.origin, env);
    if (!api) return sinEntorno();

    const agenda = "https://agenda.sancodex.com";
    const citas = "https://citas.sancodex.com";
    const ruta = slug.replace(/\.html$/, "");
    const enAgenda = url.origin === agenda;
    const enCitas = url.origin === citas;

    if (slug === "negocio") return login(context);

    // El iframe de Apariencia conserva SAMEORIGIN y los filtros de postMessage.
    const previa = ruta === "cita" && url.searchParams.get("vista_previa") === "1";
    if (enCitas && (["panel", "index", "admin", "manifest.webmanifest", "sw.js"].includes(ruta) || previa)) {
        return Response.redirect(agenda + url.pathname + url.search, 302);
    }
    if (enAgenda && ruta === "cita" && !previa) {
        return Response.redirect(citas + url.pathname + url.search, 302);
    }
    if (slug.includes(".") || RESERVADOS.includes(slug)) {
        return protegerRespuestaHtml(await context.next(), ["panel", "admin", "cita"].includes(ruta));
    }
    if (slug.length < 2 || slug.length > 60 || !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug)) {
        return new Response("No encontrado", { status: 404 });
    }
    if (enAgenda && url.searchParams.has("t")) {
        return Response.redirect(citas + url.pathname + url.search, 302);
    }

    // /elfilo/ -> /elfilo (con diagonal final se romperían las rutas relativas de css/ y js/).
    // 302 y no 301: el navegador no la guarda para siempre si algún día hay que cambiarla.
    if (url.pathname.endsWith("/")) {
        return Response.redirect(`${url.origin}/${encodeURIComponent(slug)}${url.search}`, 302);
    }

    if (enAgenda) return servirPanel(context);

    // Se pide /cita (sin .html) para que Pages no responda con una redirección.
    let respuesta = await env.ASSETS.fetch(new Request(new URL("/cita", url.origin), request));
    // Por si Pages aun así contesta con una redirección, se sigue una vez (sin cambiar la URL del cliente).
    if (respuesta.status >= 300 && respuesta.status < 400 && respuesta.headers.get("Location")) {
        respuesta = await env.ASSETS.fetch(new Request(new URL(respuesta.headers.get("Location"), url.origin), request));
    }
    if (!LECTORES_DE_ENLACES.test(request.headers.get("User-Agent") || "")) {
        return protegerRespuestaHtml(respuesta, true);
    }
    respuesta = await conVistaPrevia(respuesta, api, slug, url.origin);
    return protegerRespuestaHtml(respuesta, true);
}