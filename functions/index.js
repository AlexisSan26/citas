import { protegerRespuestaHtml } from "./_security-headers.js";
import { apiDeEntorno, sinEntorno } from "./_entorno.js";
// La raíz y las invitaciones pertenecen a Agenda Ya. Al omitir el fragmento
// en Location, el navegador conserva el original sin enviarlo al servidor.
export async function onRequest(context) {
    const url = new URL(context.request.url);
    if (!apiDeEntorno(url.origin, context.env)) return sinEntorno();
    if (url.hostname !== "citas.sancodex.com") return protegerRespuestaHtml(await context.next(), url.pathname.startsWith("/cuenta/"));
    return Response.redirect("https://agenda.sancodex.com" + url.pathname + url.search, 302);
}
