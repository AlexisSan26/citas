// El fragmento privado no llega a Pages. También puede cambiar sin recargar el panel.
function dirigirCitaPrivada() {
    if (location.hostname !== "agenda.sancodex.com" || ["/negocio", "/panel", "/panel.html"].includes(location.pathname)) return;
    if (new URLSearchParams(location.hash.slice(1)).has("t")) {
        location.replace("https://citas.sancodex.com" + location.pathname + location.search + location.hash);
    }
}
window.addEventListener("hashchange", dirigirCitaPrivada);
dirigirCitaPrivada();
