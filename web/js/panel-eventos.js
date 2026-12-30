// Eventos estáticos del panel: acciones permitidas explícitamente, sin ejecutar código desde HTML.
document.addEventListener("click", async event => {
    const control = event.target.closest("[data-panel-click]");
    if (!control) return;

    switch (control.dataset.panelClick) {
        case "reintentar": reintentarPanel(); break;
        case "cerrar-sesion": cerrarSesion(); break;
        case "cerrar-menu": cerrarMenu(); break;
        case "ir-agenda": irA("agenda"); break;
        case "ir-resumen": irA("resumen"); break;
        case "resumen-periodo": cargarResumen(control.dataset.periodo); break;
        case "ir-recordatorios": irA("recordatorios"); break;
        case "ir-servicios": irA("servicios"); break;
        case "ir-prestadores": irA("prestadores"); break;
        case "ir-horarios": irA("horarios"); break;
        case "ir-bloqueos": irA("bloqueos"); break;
        case "ir-telefonos": irA("telefonos"); break;
        case "ir-apariencia": irA("apariencia"); break;
        case "ir-enlace": irA("enlace"); break;
        case "alternar-tema": alternarTemaPanel(); break;
        case "probar-avisos": probarAvisos(); break;
        case "alternar-avisos": alternarAvisos(); break;
        case "abrir-password": abrirCambiarPassword(); break;
        case "nueva-cita-nav":
            if (await irA("agenda") && document.body.dataset.pantalla === "agenda") abrirNuevaCita();
            break;
        case "toggle-menu": toggleMenu(); break;
        case "dia-anterior": moverDiaAgenda(-1); break;
        case "dia-siguiente": moverDiaAgenda(1); break;
        case "descargar-agenda": descargarAgendaDia(); break;
        case "agenda-horas-reintentar": cargarHorasLibresAgenda(); break;
        case "agenda-reintentar": actualizarAgenda(); break;
        case "hoy-agenda": hoyAgenda(); break;
        case "agenda-plegar": alternarCalendarioAgenda(control.getAttribute("aria-expanded") !== "true"); break;
        case "agenda-mes-anterior": moverMesAgenda(-1); break;
        case "agenda-mes-siguiente": moverMesAgenda(1); break;
        case "ensayar": abrirNuevaCita({ ensayo: true }); break;
        case "cambiar-zona": cambiarZona(control); break;
        case "publicar": publicarAgenda(control); break;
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


function _idAccionPanel(control) {
    const id = Number(control.dataset.id);
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

// Acciones generadas por las listas dinámicas. Cada acción tiene una ruta explícita.
document.addEventListener("click", event => {
    const control = event.target.closest("[data-panel-action]");
    if (!control) return;
    const id = _idAccionPanel(control);
    switch (control.dataset.panelAction) {
        case "reintentar-lista":
            if (control.dataset.lista === "agenda") cargarAgenda();
            else if (control.dataset.lista === "prestadores") cargarPrestadores();
            else if (control.dataset.lista === "recordatorios") cargarRecordatorios(_recOffset);
            else if (control.dataset.lista === "servicios") cargarServicios();
            else if (control.dataset.lista === "telefonos") abrirTelefonos();
            break;
        case "onboarding-ir":
            if (["servicios", "prestadores", "horarios", "apariencia", "enlace"].includes(control.dataset.destino)) irA(control.dataset.destino);
            break;
        case "agenda-ir-dia":
            if (/^\d{4}-\d{2}-\d{2}$/.test(control.dataset.fecha)) irADiaAgenda(control.dataset.fecha);
            break;
        case "agenda-reservar-hora":
            if (/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(control.dataset.hora)) reservarHoraAgenda(control.dataset.hora);
            break;
        case "agenda-corregir-telefono": if (id) renovarEnlaceCita(id, control, true); break;
        case "agenda-renovar-enlace": if (id) renovarEnlaceCita(id, control); break;
        case "agenda-completar": if (id) completarCita(id); break;
        case "agenda-ver-mas": verMasCita(control); break;
        case "agenda-mover-cita": if (id) abrirMoverCita(id); break;
        case "agenda-cambiar-estado":
            if (id && ["no_llego", "completada"].includes(control.dataset.estado)) cambiarEstadoCita(id, control.dataset.estado);
            break;
        case "agenda-cancelar": if (id) cancelarCitaPanel(id); break;
        case "agenda-bloquear": if (id) bloquearDesdeCita(id, control); break;
        case "agenda-ver-afectada":
            if (/^\d{4}-\d{2}-\d{2}$/.test(control.dataset.fecha)) verCitaAfectada(control.dataset.fecha);
            break;
        case "bloqueo-quitar": if (id) quitarBloqueo(id, control); break;
        case "horario-quitar-descanso":
        case "horario-agregar-descanso":
        case "horario-alternar-dia":
        case "horario-alternar-distinto":
            accionHorario(control);
            break;
        case "prestador-ir-horario": if (id) irAHorario(id); break;
        case "prestador-editar": if (id) abrirFormPrestador(id); break;
        case "prestador-alternar": if (id) alternarPrestador(id, control); break;
        case "recordatorio-marcar-enviado": if (id) marcarEnviado(id, control); break;
        case "servicio-editar-variante": {
            const servicioId = Number(control.dataset.servicioId);
            if (id && Number.isSafeInteger(servicioId) && servicioId > 0) abrirFormVariante(servicioId, id);
            break;
        }
        case "servicio-editar-extra": {
            const servicioId = Number(control.dataset.servicioId);
            if (id && Number.isSafeInteger(servicioId) && servicioId > 0) abrirFormExtra(servicioId, id);
            break;
        }
        case "servicio-editar": if (id) abrirFormServicio(id); break;
        case "servicio-nueva-variante": if (id) abrirFormVariante(id); break;
        case "servicio-nuevo-extra": if (id) abrirFormExtra(id); break;
        case "servicio-alternar": if (id) alternarServicio(id, control); break;
        case "servicio-elegir-duracion":
            if (["30", "45", "60", "90", "120", "otra"].includes(control.dataset.duracion)) elegirDuracion(control.dataset.duracion);
            break;
        case "telefono-desbloquear": if (id) desbloquearTelefono(id, control); break;
        default: console.warn("Acción dinámica de panel no reconocida.");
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
        case "cargar-agenda":
            if (control.id === "agenda-fecha") sesionCachePanel.fechaManual = !!control.value;
            cargarAgenda({ sincronizarPersona: control.id === "agenda-prestador" });
            break;
        case "agenda-elegir-servicio-libre": elegirServicioLibreAgenda(); break;
        case "agenda-cargar-horas": cargarHorasLibresAgenda(); break;
        case "cargar-horarios": cargarHorarios(); break;
        case "subir-logo": subirImagen("logo", control); break;
        case "subir-portada": subirImagen("portada", control); break;
        case "elegir-dia-cita": elegirDiaCita(control.value); break;
        case "horario-turno": editarHora(control); break;
    }
});

document.addEventListener("input", event => {
    if (event.target.matches("#var-precio, #ext-precio")) _limpiarErrorPrecio(event.target);
    if (event.target.closest('[data-panel-input="resumen-bloqueo"]')) {
        pintarResumenBloqueo();
    }
});
