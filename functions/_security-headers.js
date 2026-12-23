// Cabeceras base para documentos HTML generados por Pages Functions.
// CSP/HSTS se mantienen fuera hasta completar la política y validar Report-Only.
export function protegerRespuestaHtml(respuesta) {
    const tipo = respuesta.headers.get("Content-Type") || "";
    if (!/^text\/html(?:\s*;|$)/i.test(tipo)) return respuesta;

    // Las respuestas de ASSETS/HTMLRewriter pueden tener cabeceras inmutables.
    // Se clona sin consumir el stream y se conservan status, statusText y headers.
    const protegida = new Response(respuesta.body, respuesta);
    protegida.headers.set("X-Content-Type-Options", "nosniff");
    protegida.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
    protegida.headers.set("X-Frame-Options", "SAMEORIGIN");
    protegida.headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
    return protegida;
}
