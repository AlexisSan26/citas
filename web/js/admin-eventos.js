// Eventos del superadmin: delegación explícita, sin handlers ejecutables en HTML.
document.addEventListener("click", event => {
    const control = event.target.closest("[data-admin-click]");
    if (!control) return;
    switch (control.dataset.adminClick) {
        case "anterior": cargarNegocios(paginaActual - 1); break;
        case "siguiente": cargarNegocios(paginaActual + 1); break;
        case "limpiar": $("filtros").reset(); cargarNegocios(1); break;
        case "cerrar-sesion": cerrarSesion(); break;
        case "abrir-alta": abrirAlta(); break;
        case "cerrar-alta": cerrarModal("modal-alta"); break;
        case "copiar-datos": copiarDatos(); break;
        case "cerrar-listo": cerrarListo(); break;
        case "registrar-cobro": registrarCobro(control); break;
        case "guardar-vencimiento": guardarVence(); break;
        case "cerrar-vence": cerrarModal("modal-vence"); break;
        case "abrir-factor": abrirModal("modal-factor"); break;
        case "cerrar-factor": cerrarModal("modal-factor"); break;
        case "catalogo-servicios": verSeccionCat("servicios"); break;
        case "catalogo-equipo": verSeccionCat("equipo"); break;
        case "limpiar-servicio": limpiarServicio(); break;
        case "limpiar-prestador": limpiarPrestador(); break;
        case "cerrar-catalogo": cerrarModal("modal-catalogo"); break;
        case "guardar-horario": guardarHorario(); break;
        case "cerrar-horario": cerrarModal("modal-horario"); break;
        default: console.warn("Acción de superadmin no reconocida.");
    }
});

document.addEventListener("submit", event => {
    const formulario = event.target.closest("[data-admin-submit]");
    if (!formulario) return;
    switch (formulario.dataset.adminSubmit) {
        case "filtrar": event.preventDefault(); cargarNegocios(1); break;
        case "login": iniciarSesion(event); break;
        case "guardar-alta": guardarAlta(event); break;
        case "guardar-factor": guardarFactor(event); break;
        case "guardar-servicio": guardarServicio(event); break;
        case "guardar-prestador": guardarPrestador(event); break;
    }
});

document.addEventListener("input", event => {
    const control = event.target.closest("[data-admin-input]");
    if (!control) return;
    switch (control.dataset.adminInput) {
        case "sugerir-slug": sugerirSlug(); break;
        case "slug-editado":
            _slugEditado = true;
            verSlug();
            break;
    }
});


document.addEventListener("click", event => {
    const control = event.target.closest("[data-admin-action]");
    if (!control) return;
    const id = Number(control.dataset.id);
    if (!Number.isSafeInteger(id) || id < 1) return;

    switch (control.dataset.adminAction) {
        case "abrir-catalogo": abrirCatalogo(id); break;
        case "abrir-vence": abrirVence(id); break;
        case "renovar-invitacion": renovarInvitacion(id, control); break;
        case "cambiar-activo": cambiarActivo(id, control); break;
        case "editar-servicio": editarServicio(id); break;
        case "editar-prestador": editarPrestador(id); break;
        case "abrir-horario": abrirHorario(id); break;
        default: console.warn("Acción dinámica de superadmin no reconocida.");
    }
});

document.getElementById("horarios-semana").addEventListener("click", event => {
    const control = event.target.closest("[data-panel-action]");
    if (control) accionHorario(control);
});

document.getElementById("horarios-semana").addEventListener("change", event => {
    const control = event.target.closest('[data-panel-change="horario-turno"]');
    if (control) editarHora(control);
});

document.addEventListener("keydown", event => {
    const modal = dialogosAdmin.at(-1)?.modal;
    if (!modal || event.defaultPrevented) return;
    if (event.key === "Escape") {
        event.preventDefault();
        cerrarModal(modal.id);
    } else if (event.key === "Tab") {
        const titulo = modal.querySelector("h5");
        const controles = [...modal.querySelectorAll("input, select, textarea, button, a[href]")]
            .filter(el => !el.disabled && el.tabIndex >= 0 && el.getClientRects().length);
        const ultimo = controles.at(-1);
        if (!ultimo || !modal.contains(document.activeElement)) {
            event.preventDefault();
            titulo.focus();
        } else if (event.shiftKey && [titulo, controles[0]].includes(document.activeElement)) {
            event.preventDefault();
            ultimo.focus();
        } else if (!event.shiftKey && document.activeElement === ultimo) {
            event.preventDefault();
            controles[0].focus();
        }
    }
});
