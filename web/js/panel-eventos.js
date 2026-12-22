// Eventos estáticos del panel: acciones permitidas explícitamente, sin ejecutar código desde HTML.
document.addEventListener("click", event => {
    const control = event.target.closest("[data-panel-click]");
    if (!control) return;

    switch (control.dataset.panelClick) {
        case "reintentar": reintentarPanel(); break;
        case "cerrar-sesion": cerrarSesion(); break;
        case "cerrar-menu": cerrarMenu(); break;
        case "ir-agenda": irA("agenda"); break;
        case "ir-recordatorios": irA("recordatorios"); break;
        case "ir-servicios": irA("servicios"); break;
        case "ir-prestadores": irA("prestadores"); break;
        case "ir-horarios": irA("horarios"); break;
        case "ir-bloqueos": irA("bloqueos"); break;
        case "ir-telefonos": irA("telefonos"); break;
        case "ir-apariencia": irA("apariencia"); break;
        case "ir-enlace": irA("enlace"); break;
        case "alternar-tema": alternarTemaPanel(); break;
        case "alternar-avisos": alternarAvisos(); break;
        case "abrir-password": abrirCambiarPassword(); break;
        case "nueva-cita-nav":
            irA("agenda");
            abrirNuevaCita();
            break;
        case "toggle-menu": toggleMenu(); break;
        case "dia-anterior": moverDiaAgenda(-1); break;
        case "dia-siguiente": moverDiaAgenda(1); break;
        case "hoy-agenda": hoyAgenda(); break;
        case "nueva-cita": abrirNuevaCita(); break;
        case "recordatorios-hoy": cargarRecordatorios(0); break;
        case "recordatorios-manana": cargarRecordatorios(1); break;
        case "nuevo-servicio": abrirFormServicio(); break;
        case "nuevo-prestador": abrirFormPrestador(); break;
        case "guardar-horarios": guardarHorarios(); break;
        case "bloqueo-horas": elegirTipoBloqueo("horas"); break;
        case "bloqueo-dia": elegirTipoBloqueo("dia"); break;
        case "bloqueo-varios": elegirTipoBloqueo("varios"); break;
        case "bloqueo-hoy": diaRapido(0); break;
        case "bloqueo-manana": diaRapido(1); break;
        case "crear-bloqueo": crearBloqueo(); break;
        case "bloquear-telefono": bloquearDesdeFormulario(); break;
        default:
            console.warn("Acción de panel no reconocida.");
    }
});

document.addEventListener("submit", event => {
    const formulario = event.target.closest('[data-panel-submit="login"]');
    if (!formulario) return;
    iniciarSesion(event);
});


document.addEventListener("change", event => {
    const control = event.target.closest("[data-panel-change]");
    if (!control) return;
    switch (control.dataset.panelChange) {
        case "cargar-agenda": cargarAgenda(); break;
        case "cargar-horarios": cargarHorarios(); break;
    }
});

document.addEventListener("input", event => {
    if (event.target.closest('[data-panel-input="resumen-bloqueo"]')) {
        pintarResumenBloqueo();
    }
});
