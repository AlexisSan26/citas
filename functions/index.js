import { apiDeEntorno, sinEntorno } from "./_entorno.js";
// La raíz y las invitaciones pertenecen a Agenda Ya. Al omitir el fragmento
// en Location, el navegador conserva el original sin enviarlo al servidor.
export function onRequest(context) {
    const url = new URL(context.request.url);
    if (!apiDeEntorno(url.origin, context.env)) return sinEntorno();
    if (url.hostname !== "citas.sancodex.com") return context.next();
    return Response.redirect("https://agenda.sancodex.com" + url.pathname + url.search, 302);
}
