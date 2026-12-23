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
        case "agenda-mes-anterior": moverMesAgenda(-1); break;
        case "agenda-mes-siguiente": moverMesAgenda(1); break;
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
        case "onboarding-reintentar": cargarOnboarding(); break;
        case "agenda-ir-dia":
            if (/^\d{4}-\d{2}-\d{2}$/.test(control.dataset.fecha)) irADiaAgenda(control.dataset.fecha);
            break;
        case "agenda-reservar-hora":
            if (/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(control.dataset.hora)) reservarHoraAgenda(control.dataset.hora);
            break;
        case "agenda-completar": if (id) completarCita(id); break;
        case "agenda-ver-mas": verMasCita(control); break;
        case "agenda-mover-cita": if (id) abrirMoverCita(id); break;
        case "agenda-cambiar-estado":
            if (id && ["no_llego", "completada"].includes(control.dataset.estado)) cambiarEstadoCita(id, control.dataset.estado);
            break;
        case "agenda-cancelar": if (id) cancelarCitaPanel(id); break;
        case "agenda-bloquear": if (id) bloquearDesdeCita(id); break;
        case "agenda-ver-afectada":
            if (/^\d{4}-\d{2}-\d{2}$/.test(control.dataset.fecha)) verCitaAfectada(control.dataset.fecha);
            break;
        case "bloqueo-quitar": if (id) quitarBloqueo(id); break;
        case "horario-quitar-descanso": {
            const clave = control.dataset.clave, indice = Number(control.dataset.indice);
            if (/^(g|[0-6])$/.test(clave) && Number.isInteger(indice) && indice >= 0) quitarDescanso(clave, indice);
            break;
        }
        case "horario-agregar-descanso":
            if (/^(g|[0-6])$/.test(control.dataset.clave)) agregarDescanso(control.dataset.clave);
            break;
        case "horario-alternar-dia": {
            const dia = Number(control.dataset.dia);
            if (Number.isInteger(dia) && dia >= 0 && dia <= 6) alternarDia(dia);
            break;
        }
        case "horario-alternar-distinto": {
            const dia = Number(control.dataset.dia);
            if (Number.isInteger(dia) && dia >= 0 && dia <= 6 && ["true", "false"].includes(control.dataset.distinto)) alternarDistinto(dia, control.dataset.distinto === "true");
            break;
        }
        case "prestador-ir-horario": if (id) irAHorario(id); break;
        case "prestador-editar": if (id) abrirFormPrestador(id); break;
        case "prestador-alternar": if (id) alternarPrestador(id); break;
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
        case "servicio-alternar": if (id) alternarServicio(id); break;
        case "servicio-elegir-duracion":
            if (["30", "45", "60", "90", "120", "otra"].includes(control.dataset.duracion)) elegirDuracion(control.dataset.duracion);
            break;
        case "telefono-desbloquear": if (id) desbloquearTelefono(id); break;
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
        case "cargar-agenda": cargarAgenda({ sincronizarPersona: control.id === "agenda-prestador" }); break;
        case "agenda-elegir-servicio-libre": elegirServicioLibreAgenda(); break;
        case "agenda-cargar-horas": cargarHorasLibresAgenda(); break;
        case "cargar-horarios": cargarHorarios(); break;
        case "subir-logo": subirImagen("logo", control); break;
        case "subir-portada": subirImagen("portada", control); break;
        case "elegir-dia-cita": elegirDiaCita(control.value); break;
        case "horario-turno": {
            const clave = control.dataset.clave;
            const indice = Number(control.dataset.indice);
            const campo = control.dataset.campo;
            if (/^(g|[0-6])$/.test(clave) && Number.isInteger(indice) && indice >= 0 && ["ini", "fin"].includes(campo)) {
                cambiarTurno(clave, indice, campo, control.value);
            }
            break;
        }
    }
});

document.addEventListener("input", event => {
    if (event.target.closest('[data-panel-input="resumen-bloqueo"]')) {
        pintarResumenBloqueo();
    }
});
