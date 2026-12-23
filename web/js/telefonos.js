// Pantalla de números bloqueados: el dueño frena a quien agenda en falso.
// El bloqueo vale solo en su negocio y no cancela citas que ese número ya tenga.
let _telefonosBloqueados = [];

async function abrirTelefonos() {
    const lista = document.getElementById("telefonos-lista");
    try {
        _telefonosBloqueados = await api("/panel/telefonos_bloqueados");
        lista.innerHTML = _htmlTelefonos();
    } catch (e) {
        lista.innerHTML = htmlEstadoError(e.message, "telefonos");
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
    try {
        await api("/panel/telefonos_bloqueados", "POST", { telefono, motivo: motivo || null });
        mostrarToast("Número bloqueado");
        return true;
    } catch (e) {
        mostrarToast(e.message, true);
        return false;
    }
}

async function bloquearDesdeFormulario() {
    const campo = document.getElementById("tel-bloq-numero");
    const motivo = document.getElementById("tel-bloq-motivo");
    if (!campo.value.trim()) { mostrarToast("Escribe el número a bloquear", true); return; }
    if (await bloquearTelefono(campo.value, motivo.value.trim())) {
        campo.value = "";
        motivo.value = "";
        abrirTelefonos();
    }
}

// Desde una cita de la agenda: un toque en «Bloquear número».
async function bloquearDesdeCita(id) {
    const cita = _citasAgenda.find(c => c.id === id);
    if (!cita || !cita.cliente_telefono) return;
    if (!confirm(`¿Bloquear el ${_formatoTelefono(cita.cliente_telefono)}? Ya no podrá agendar en tu página. Su cita actual no se cancela: eso lo decides tú.`)) return;
    await bloquearTelefono(cita.cliente_telefono, `Cita de ${cita.cliente_nombre}`.slice(0, 120));
}

async function desbloquearTelefono(id) {
    if (!confirm("¿Desbloquear este número? Podrá volver a agendar.")) return;
    try {
        await api(`/panel/telefonos_bloqueados/${id}`, "DELETE");
        mostrarToast("Número desbloqueado");
    } catch (e) {
        mostrarToast(e.message, true);
    }
    abrirTelefonos();
}
