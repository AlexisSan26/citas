// Pages sirve /entorno.js como script clásico, antes del primer consumidor de la API.
import { apiDeEntorno, sinEntorno } from "./_entorno.js";

export function onRequest({ request, env }) {
    const origen = new URL(request.url).origin;
    const api = apiDeEntorno(origen, env);
    if (!api) return sinEntorno();
    const codigo = `const API_URL = location.origin === ${JSON.stringify(origen)}
        ? ${JSON.stringify(api)} : (() => { throw new Error("Origen no autorizado"); })();`;
    return new Response(codigo, { headers: {
        "Content-Type": "application/javascript; charset=utf-8", "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff"
    } });
}
