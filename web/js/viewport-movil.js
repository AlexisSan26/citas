// El viewport visual cambia de tamaño al abrir el teclado en algunos navegadores.
(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;

    const raiz = document.documentElement;
    const movil = window.matchMedia("(max-width: 991.98px)");
    let frame = 0;
    let revisarCampo = false;

    function actualizar() {
        frame = 0;
        if (!movil.matches || Math.abs(viewport.scale - 1) > 0.02) {
            raiz.style.removeProperty("--alto-visible-movil");
            raiz.style.removeProperty("--desplazamiento-visible-movil");
            revisarCampo = false;
            return;
        }

        raiz.style.setProperty("--alto-visible-movil", `${Math.round(viewport.height)}px`);
        raiz.style.setProperty("--desplazamiento-visible-movil", `${Math.round(viewport.offsetTop)}px`);

        const campo = document.activeElement;
        if (revisarCampo && campo?.matches("input:not([type=checkbox]):not([type=radio]), textarea, select")) {
            const posicion = campo.getBoundingClientRect();
            const fondo = viewport.offsetTop + viewport.height;
            if (posicion.top < viewport.offsetTop || posicion.bottom + 12 > fondo) {
                campo.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "instant" });
            }
        }
        revisarCampo = false;
    }

    function programar(alCambiarTamano = false) {
        revisarCampo ||= alCambiarTamano;
        if (!frame) frame = window.requestAnimationFrame(actualizar);
    }

    viewport.addEventListener("resize", () => programar(true));
    viewport.addEventListener("scroll", () => programar());
    movil.addEventListener?.("change", () => programar());
    programar();
})();
