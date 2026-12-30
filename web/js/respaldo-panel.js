// Funciona aunque falten auth.js o los manejadores de botones del panel.
(() => {
    const arranque = document.getElementById("pantalla-arranque");
    const error = document.getElementById("pantalla-error");
    function reintentarCarga() {
        if (arranque.classList.contains("oculto")) return;
        arranque.classList.add("oculto");
        document.getElementById("error-msg").textContent = "No se pudo cargar el panel. Revisa tu conexión y vuelve a intentarlo.";
        error.querySelector('[data-panel-click="cerrar-sesion"]').hidden = true;
        const boton = error.querySelector('[data-panel-click="reintentar"]');
        boton.removeAttribute("data-panel-click");
        boton.addEventListener("click", () => location.reload());
        error.classList.remove("oculto");
    }

    function fallo(evento) {
        const archivo = evento.target;
        if (archivo instanceof HTMLScriptElement && !archivo.async) reintentarCarga();
    }

    // Los scripts locales son síncronos. Google carga aparte y es opcional.
    window.addEventListener("error", fallo, true);
    const plazo = setTimeout(reintentarCarga, 20000);
    document.addEventListener("DOMContentLoaded", () => {
        clearTimeout(plazo);
        window.removeEventListener("error", fallo, true);
        if (typeof iniciarPanel !== "function") reintentarCarga();
    }, { once: true });
})();
