// Configura los enlaces comerciales de WhatsApp de la portada.
(function () {
    if (window.location.hostname !== "agenda.sancodex.com") {
        document.querySelectorAll("[data-ejemplo]").forEach(a => { a.href = "/cita.html?n=elfilo"; });
    }
    const WHATSAPP = "522283176091";
    const MENSAJE = "Hola, quiero informes de Agenda Ya para mi negocio.";
    if (!/^52\d{10}$/.test(WHATSAPP)) return;
    document.querySelectorAll("[data-wa]").forEach(function (enlace) {
        enlace.href = `https://wa.me/${WHATSAPP}?text=${encodeURIComponent(MENSAJE)}`;
        enlace.target = "_blank";
        enlace.rel = "noopener";
        enlace.hidden = false;
    });
})();
