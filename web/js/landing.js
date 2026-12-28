// Contadores agregados. La navegación nunca espera la respuesta de la API.
(function () {
    if (typeof API_URL !== "string") return;
    const opciones = { credentials: "omit", referrerPolicy: "no-referrer", redirect: "error" };
    document.querySelectorAll("[data-clic]").forEach(enlace => {
        enlace.addEventListener("click", () => {
            fetch(API_URL + "/comercial/clic/" + enlace.dataset.clic,
                { ...opciones, method: "POST", keepalive: true }).catch(() => {});
        });
    });
    async function oferta() {
        const anuncio = document.getElementById("fundador");
        anuncio.hidden = true;
        try {
            const r = await fetch(API_URL + "/comercial/oferta", { ...opciones, cache: "no-store" });
            if (r.ok) anuncio.hidden = (await r.json()).fundador_disponible !== true;
        } catch { /* Sin confirmación de disponibilidad se muestran solo los precios regulares. */ }
    }
    window.addEventListener("pageshow", oferta);
})();
