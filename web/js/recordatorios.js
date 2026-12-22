// Pantalla de recordatorios: un botón de WhatsApp por cliente, con el mensaje ya escrito.
let _recOffset = 0;  // 0 = hoy, 1 = mañana

function abrirRecordatorios() {
    cargarRecordatorios(_recOffset);
}

async function cargarRecordatorios(offset, silencioso = false) {
    _recOffset = offset;
    document.getElementById("rec-btn-hoy").className = "btn " + (offset === 0 ? "btn-dark" : "btn-outline-dark");
    document.getElementById("rec-btn-manana").className = "btn " + (offset === 1 ? "btn-dark" : "btn-outline-dark");

    const lista = document.getElementById("rec-lista");
    const fecha = sumarDias(hoyMX(), offset);
    if (!silencioso) lista.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const citas = await api(`/panel/recordatorios?fecha=${fecha}`);
        if (offset !== _recOffset) return;  // el dueño ya cambió de día
        lista.innerHTML = _htmlRecordatorios(fecha, citas);
    } catch (e) {
        if (offset !== _recOffset) return;
        lista.innerHTML = htmlEstadoError(e.message, "recordatorios");
    }
}

function _htmlRecordatorios(fecha, citas) {
    const pendientes = citas.filter(c => !c.recordatorio_enviado).length;
    const cabecera = `<div class="text-muted mb-2">${esc(fechaLarga(fecha).replace(/^./, l => l.toUpperCase()))} · ${
        citas.length ? `${pendientes} por enviar de ${citas.length}` : "sin citas"}</div>`;
    if (!citas.length) return cabecera + '<div class="vacio">No hay citas activas para recordar</div>';

    return cabecera + citas.map(c => `
        <div class="tarjeta">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-hora">${_hora12Cita(c.hora_inicio)}</div>
                    <div class="tarjeta-titulo">${esc(c.cliente_nombre)}</div>
                    <div class="tarjeta-detalle">${esc(c.servicio)} · ${esc(c.prestador)}</div>
                </div>
                ${c.recordatorio_enviado ? '<span class="chip chip-completada"><i class="bi bi-check2-circle" aria-hidden="true"></i> Enviado</span>' : ""}
            </div>
            <div class="acciones">
                <a class="btn ${c.recordatorio_enviado ? "btn-outline-success" : "btn-success"}"
                   href="${esc(c.whatsapp_url)}" target="_blank" rel="noopener"
                   data-panel-action="recordatorio-marcar-enviado" data-id="${c.id}">${c.recordatorio_enviado ? "Enviar de nuevo" : '<i class="bi bi-whatsapp" aria-hidden="true"></i> Enviar recordatorio'}</a>
            </div>
        </div>`).join("");
}

// Se llama al tocar el botón: WhatsApp se abre y aquí queda anotado que ya se avisó.
async function marcarEnviado(id) {
    try {
        await api(`/panel/recordatorios/${id}/enviado`, "PUT");
    } catch (e) {
        mostrarToast(e.message, true);
        return;
    }
    cargarRecordatorios(_recOffset, true);
}