// Cloudflare Pages Function: panel del dueño.
//   /negocio         ->  login
//   /negocio/elfilo  ->  panel, con el nombre del negocio en la dirección
// En los dos casos sirve web/panel.html sin cambiar la URL.

export async function onRequest(context) {
    const { request, env } = context;
    const url = new URL(request.url);

    // /negocio/elfilo/ -> /negocio/elfilo
    if (url.pathname.endsWith("/")) {
        return Response.redirect(`${url.origin}${url.pathname.replace(/\/+$/, "")}${url.search}`, 302);
    }

    let respuesta = await env.ASSETS.fetch(new Request(new URL("/panel", url.origin), request));
    if (respuesta.status >= 300 && respuesta.status < 400 && respuesta.headers.get("Location")) {
        respuesta = await env.ASSETS.fetch(new Request(new URL(respuesta.headers.get("Location"), url.origin), request));
    }

    // panel.html usa rutas relativas (css/, js/): <base> hace que se busquen desde la raíz del sitio.
    return new HTMLRewriter()
        .on("head", { element(head) { head.prepend('<base href="/">', { html: true }); } })
        .transform(respuesta);
}