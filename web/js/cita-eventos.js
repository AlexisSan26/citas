// Delegación de eventos para la página pública de citas.
// Las acciones están declaradas explícitamente: no se evalúan cadenas recibidas del DOM.
const ACCIONES_CITA = {
    "reintentar": () => _token ? iniciarMiCita(_token) : cargarAgendaPublica(_slug),
    "mis-citas": () => abrirMisCitas(),
    "confirmar": () => confirmar(),
    "recuperar-reserva": () => _negocio ? confirmar() : cargarAgendaPublica(_slug),
    "volver-agendar": () => volverAAgendar(),
    "copiar-enlace": () => copiarMiEnlace(),
    "agendar-otra": () => agendarOtra(),
    "abrir-reprogramar": () => abrirReprogramar(),
    "cancelar-cita": () => cancelarMiCita(),
    "confirmar-reprogramar": () => confirmarReprogramar(),
    "continuar-servicio": () => _continuarServicio(),
    "volver-servicios": () => volverAServicios(),
};

const ACCIONES_CITA_CON_PARAMETROS = {
    "desplazar-fechas": (control) => desplazarFechas(control.dataset.tira, Number(control.dataset.direccion)),
    "elegir-servicio": (control) => elegirServicio(Number(control.dataset.id), control, Number(control.dataset.raiz)),
    "elegir-prestador": (control) => elegirPrestador(Number(control.dataset.id), control),
    "elegirDia": (control) => elegirDia(control.dataset.fecha, control),
    "elegirHora": (control) => elegirHora(control.dataset.hora, control),
    "elegirDiaRep": (control) => elegirDiaRep(control.dataset.fecha, control),
    "elegirHoraRep": (control) => elegirHoraRep(control.dataset.hora, control),
};

document.addEventListener("click", event => {
    if (!(event.target instanceof Element)) return;
    const control = event.target.closest("[data-accion]");
    if (!control) return;

    const accion = control.dataset.accion;
    const ejecutar = ACCIONES_CITA[accion];
    if (typeof ejecutar === "function") {
        ejecutar();
        return;
    }

    const ejecutarConParametros = ACCIONES_CITA_CON_PARAMETROS[accion];
    if (typeof ejecutarConParametros === "function") ejecutarConParametros(control);
});

document.addEventListener("scroll", event => {
    const id = event.target.id;
    if (id === "tira-dias" || id === "rep-tira-dias") actualizarFlechasFechas(id);
}, true);

document.addEventListener("change", event => {
    if (!(event.target instanceof Element) || !event.target.matches(".extra-seleccionado")) return;
    _limpiarCotizacionPublica();
    _ocultarPasos("paso-prestador");
    _sel.extrasIds = [];
    $("extras-error").textContent = "";
    actualizarResumenReserva("servicio");
});
