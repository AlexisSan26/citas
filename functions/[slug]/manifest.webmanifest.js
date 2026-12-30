import { apiDeEntorno, sinEntorno } from "../_entorno.js";
import { RESERVADOS } from "../[slug].js";


export async function onRequest({ request, params, env }) {
    const url = new URL(request.url);
    const api = apiDeEntorno(url.origin, env);
    if (!api) return sinEntorno();
    const slug = String(params.slug).toLowerCase();
    if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug) || RESERVADOS.includes(slug)) {
        return new Response("No encontrado", { status: 404 });
    }
    if (url.hostname === "citas.sancodex.com") {
        return Response.redirect("https://agenda.sancodex.com" + url.pathname + url.search, 302);
    }
    const generico = async () => {
        const base = await env.ASSETS.fetch(new URL("/manifest.webmanifest", url.origin));
        return Response.json({ ...await base.json(), id: `/${slug}`, start_url: `/${slug}` },
            { headers: { "Content-Type": "application/manifest+json" } });
    };
    let negocio;
    try {
        const r = await fetch(`${api}/publico/${encodeURIComponent(slug)}`, { signal: AbortSignal.timeout(8000), redirect: "manual" });
        if (!r.ok) return generico();
        negocio = await r.json();
    } catch (e) {
        return generico();
    }
    if (!(negocio.logo_url || "").startsWith("/publico/")) return generico();

    const version = new URL(negocio.logo_url, api).searchParams;
    version.set("icono", "2");   // Renueva también los iconos de los logos existentes.
    const icono = (lado, maskable) => ({
        src: `${api}/publico/${encodeURIComponent(slug)}/icono/${lado}?${version}${maskable ? "&maskable=true" : ""}`,
        sizes: `${lado}x${lado}`, type: "image/png", purpose: maskable ? "maskable" : "any",
    });
    return new Response(JSON.stringify({
        id: `/${slug}`, name: negocio.nombre, short_name: negocio.nombre,
        description: "Panel del dueño: las citas de tu negocio",
        start_url: `/${slug}`, scope: "/", display: "standalone", orientation: "portrait",
        background_color: "#10243f", theme_color: "#10243f", lang: "es-MX",
        icons: [icono(192), icono(512), icono(512, true)],
    }), { headers: { "Content-Type": "application/manifest+json" } });
}
