// Aplicar la preferencia antes de pintar el contenido para evitar un destello de tema.
try { document.documentElement.dataset.theme = localStorage.getItem("agendaYaTema") || "light"; } catch (e) {}

// Preferencia visual del panel; independiente de la apariencia pública del negocio.
(function () {
    const CLAVE = "agendaYaTema";
    function aplicarTema(tema) {
        const elegido = tema === "dark" ? "dark" : "light";
        document.body.dataset.theme = elegido;
        document.documentElement.dataset.theme = elegido;
        const icono = document.getElementById("tema-panel-icono");
        const texto = document.getElementById("tema-panel-texto");
        const boton = document.getElementById("btn-tema-panel");
        if (icono) icono.className = `bi ${elegido === "dark" ? "bi-sun" : "bi-moon-stars"}`;
        if (texto) texto.textContent = elegido === "dark" ? "Claro" : "Oscuro";
        if (boton) boton.setAttribute("aria-label", elegido === "dark" ? "Cambiar a modo claro" : "Cambiar a modo oscuro");
    }
    window.alternarTemaPanel = function () {
        const actual = document.body.dataset.theme || document.documentElement.dataset.theme;
        const siguiente = actual === "dark" ? "light" : "dark";
        try { localStorage.setItem(CLAVE, siguiente); } catch (e) {}
        aplicarTema(siguiente);
    };
    document.addEventListener("DOMContentLoaded", function () {
        let guardado = "light";
        try { guardado = localStorage.getItem(CLAVE) || "light"; } catch (e) {}
        aplicarTema(guardado);
    });
})();