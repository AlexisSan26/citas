// Cloudflare Pages Function: dirección corta por negocio.
//   /elfilo  ->  sirve la página de citas (web/cita.html) sin cambiar la URL.
// Todo lo demás (/panel, /cita, /index, /css, /js, archivos con punto) se sirve normal.
// La lista RESERVADOS debe coincidir con SLUGS_RESERVADOS en web/js/cita.js.

const RESERVADOS = ["panel", "negocio", "cita", "index", "admin", "api", "css", "js", "static", "assets"];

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
    return respuesta;
}
