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
        case "seleccionar-enlace": control.select(); break;
        case "copiar-enlace": copiarEnlace(); break;
        case "descargar-qr": descargarQR(); break;
        case "apariencia-datos": verSeccionAp("datos"); break;
        case "apariencia-diseno": verSeccionAp("diseno"); break;
        case "apariencia-imagenes": verSeccionAp("imagenes"); break;
        case "plantilla-clasica": elegirPlantilla("clasica"); break;
        case "plantilla-moderna": elegirPlantilla("moderna"); break;
        case "plantilla-elegante": elegirPlantilla("elegante"); break;
        case "quitar-logo": quitarImagen("logo"); break;
        case "quitar-portada": quitarImagen("portada"); break;
        case "guardar-apariencia": guardarApariencia(); break;
        case "guardar-servicio": guardarServicio(); break;
        case "cerrar-servicio": cerrarModal("modal-servicio"); break;
        case "guardar-variante": guardarVariante(); break;
        case "cerrar-variante": cerrarModal("modal-variante"); break;
        case "guardar-extra": guardarExtra(); break;
        case "cerrar-extra": cerrarModal("modal-extra"); break;
        case "guardar-prestador": guardarPrestador(); break;
        case "cerrar-prestador": cerrarModal("modal-prestador"); break;
        case "guardar-cita": guardarCita(); break;
        case "cerrar-cita": cerrarModal("modal-cita"); break;
        case "cerrar-avisar": cerrarModal("modal-avisar"); break;
        case "cerrar-afectadas": cerrarModal("modal-afectadas"); break;
        case "guardar-password": guardarCambiarPassword(); break;
        case "cerrar-password": cerrarModal("modal-pwd"); break;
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
        case "subir-logo": subirImagen("logo", control); break;
        case "subir-portada": subirImagen("portada", control); break;
        case "elegir-dia-cita": elegirDiaCita(control.value); break;
    }
});

document.addEventListener("input", event => {
    if (event.target.closest('[data-panel-input="resumen-bloqueo"]')) {
        pintarResumenBloqueo();
    }
});
