// Pantalla de números bloqueados: el dueño frena a quien agenda en falso.
// El bloqueo vale solo en su negocio y no cancela citas que ese número ya tenga.
let _telefonosBloqueados = [];

let _telefonosReq = 0;

async function abrirTelefonos() {
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return;
    const req = ++_telefonosReq;
    const vigente = () => req === _telefonosReq && cachePanelVigente(sesion);
    const lista = document.getElementById("telefonos-lista");
    _telefonosBloqueados = [];
    lista.textContent = "Cargando…";
    try {
        const telefonos = await api("/panel/telefonos_bloqueados");
        if (!vigente()) return;
        _telefonosBloqueados = telefonos;
        lista.innerHTML = _htmlTelefonos();
    } catch (e) {
        if (vigente()) lista.innerHTML = htmlEstadoError(e.message, "telefonos");
    }
}

function _formatoTelefono(t) {
    return String(t).replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
}

function _htmlTelefonos() {
    if (!_telefonosBloqueados.length) return '<div class="vacio">No tienes números bloqueados</div>';
    return _telefonosBloqueados.map(t => `
        <div class="tarjeta">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-titulo"><i class="bi bi-telephone" aria-hidden="true"></i> ${esc(_formatoTelefono(t.telefono))}</div>
                    ${t.motivo ? `<div class="tarjeta-detalle">${esc(t.motivo)}</div>` : ""}
                </div>
            </div>
            <div class="acciones">
                <button class="btn btn-outline-danger btn-sm" data-panel-action="telefono-desbloquear" data-id="${t.id}">Desbloquear</button>
            </div>
        </div>`).join("");
}

async function bloquearTelefono(telefono, motivo) {
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return false;
    try {
        await api("/panel/telefonos_bloqueados", "POST", { telefono, motivo: motivo || null });
        if (!cachePanelVigente(sesion)) return false;
        mostrarToast("Número bloqueado");
        return true;
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
        return false;
    }
}

async function bloquearDesdeFormulario(boton = document.querySelector('[data-panel-click="bloquear-telefono"]')) {
    const campo = document.getElementById("tel-bloq-numero");
    const motivo = document.getElementById("tel-bloq-motivo");
    if (!campo.value.trim()) { mostrarToast("Escribe el número a bloquear", true); return; }
    const sesion = sesionCachePanel;
    return guardarUnaVez(boton, async () => {
        if (await bloquearTelefono(campo.value, motivo.value.trim()) && cachePanelVigente(sesion)) {
            campo.value = "";
            motivo.value = "";
            abrirTelefonos();
        }
    });
}

// Desde una cita de la agenda: un toque en «Bloquear número».
async function bloquearDesdeCita(id, boton) {
    const cita = _citasAgenda.find(c => c.id === id);
    if (!cita || !cita.cliente_telefono) return;
    const vigente = contextoCita(id);
    if (!await pedirDecision({ origen: boton, titulo: "Bloquear número", accion: "Bloquear número", peligro: true, vigente,
        mensaje: `${datosCitaDialogo(cita)} · ${_formatoTelefono(cita.cliente_telefono)}\nPodrá ver y cancelar sus citas. Solo tú podrás moverlas. No podrá agendar.` })
        || !vigente()) return;
    return guardarUnaVez(boton, () => bloquearTelefono(cita.cliente_telefono, `Cita de ${cita.cliente_nombre}`.slice(0, 120)));
}

async function desbloquearTelefono(id, boton) {
    const registro = _telefonosBloqueados.find(t => t.id === id);
    if (!registro) return;
    const vigente = contextoDialogo(() => _telefonosBloqueados.find(t => t.id === id));
    if (!await pedirDecision({ origen: boton, titulo: "Desbloquear número", accion: "Desbloquear", vigente,
        mensaje: `El ${_formatoTelefono(registro.telefono)} podrá volver a agendar.` }) || !vigente()) return;
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return;
    return guardarUnaVez(boton, async () => {
        try {
            await api(`/panel/telefonos_bloqueados/${id}`, "DELETE");
            if (cachePanelVigente(sesion)) mostrarToast("Número desbloqueado");
        } catch (e) {
            if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
        }
        if (cachePanelVigente(sesion)) abrirTelefonos();
    });
}
