// Cabeceras base para documentos HTML generados por Pages Functions.
export function protegerRespuestaHtml(respuesta, excluirIndice = false) {
    const tipo = respuesta.headers.get("Content-Type") || "";
    if (!/^text\/html(?:\s*;|$)/i.test(tipo)) return respuesta;

    // Las respuestas de ASSETS/HTMLRewriter pueden tener cabeceras inmutables.
    // Se clona sin consumir el stream y se conservan status, statusText y headers.
    const protegida = new Response(respuesta.body, respuesta);
    protegida.headers.set("X-Content-Type-Options", "nosniff");
    protegida.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
    protegida.headers.set("X-Frame-Options", "SAMEORIGIN");
    protegida.headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
    protegida.headers.set("Content-Security-Policy", "base-uri 'none'; object-src 'none'; frame-ancestors 'self'");
    protegida.headers.set("Content-Security-Policy-Report-Only", "default-src 'self'; script-src 'self' https://accounts.google.com https://challenges.cloudflare.com; connect-src 'self' https://agenda-ya-api-epsh.onrender.com https://accounts.google.com; style-src 'self' https://cdn.jsdelivr.net https://fonts.googleapis.com https://accounts.google.com; style-src-attr 'unsafe-inline'; font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; img-src 'self' https://agenda-ya-api-epsh.onrender.com blob: data:; frame-src 'self' https://accounts.google.com https://challenges.cloudflare.com; object-src 'none'; base-uri 'none'; report-to csp");
    protegida.headers.set("Strict-Transport-Security", "max-age=300");
    if (excluirIndice) protegida.headers.set("X-Robots-Tag", "noindex, nofollow, noarchive");
    return protegida;
}
