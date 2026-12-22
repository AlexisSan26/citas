// Delegación de eventos para los controles estáticos de la página pública de citas.
// Las acciones están declaradas explícitamente: no se evalúan cadenas recibidas del DOM.
const ACCIONES_CITA = {
    "reintentar": () => window.location.reload(),
    "mis-citas": () => abrirMisCitas(),
    "confirmar": () => confirmar(),
    "volver-agendar": () => volverAAgendar(),
    "copiar-enlace": () => copiarMiEnlace(),
    "agendar-otra": () => agendarOtra(),
    "abrir-reprogramar": () => abrirReprogramar(),
    "cancelar-cita": () => cancelarMiCita(),
    "confirmar-reprogramar": () => confirmarReprogramar(),
};

document.addEventListener("click", event => {
    if (!(event.target instanceof Element)) return;
    const control = event.target.closest("[data-accion]");
    if (!control) return;

    const accion = control.dataset.accion;
    const ejecutar = ACCIONES_CITA[accion];
    if (typeof ejecutar !== "function") return;

    ejecutar();
});
