// Pantalla de recordatorios: un botón de WhatsApp por cliente, con el mensaje ya escrito.
let _recOffset = 0;  // 0 = hoy, 1 = mañana
let _recPeticion = 0;
let _recFecha = "";
let _citasRecordatorios = [];

function abrirRecordatorios() {
    return cargarRecordatorios(_recOffset);
}

async function cargarRecordatorios(offset, silencioso = false) {
    _recOffset = offset;
    const peticion = ++_recPeticion;
    ["rec-btn-hoy", "rec-btn-manana"].forEach((id, dia) => {
        const boton = document.getElementById(id);
        boton.className = "btn " + (offset === dia ? "btn-dark" : "btn-outline-dark");
        boton.setAttribute("aria-pressed", String(offset === dia));
    });

    const lista = document.getElementById("rec-lista");
    const fecha = sumarDias(hoyMX(), offset);
    if (!silencioso) lista.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const citas = await api(`/panel/recordatorios?fecha=${fecha}`);
        if (peticion !== _recPeticion) return;
        _recFecha = fecha;
        _citasRecordatorios = citas;
        lista.innerHTML = _htmlRecordatorios(fecha, citas);
    } catch (e) {
        if (peticion !== _recPeticion) return;
        _citasRecordatorios = [];
        lista.innerHTML = htmlEstadoError(e.message, "recordatorios");
    }
}

function _htmlRecordatorios(fecha, citas) {
    const pendientes = citas.filter(c => !c.recordatorio_enviado).length;
    const cabecera = `<div class="text-muted mb-2">${esc(fechaLarga(fecha).replace(/^./, l => l.toUpperCase()))} · ${
        citas.length ? `${pendientes} sin marcar de ${citas.length}` : "sin citas"}</div>`;
    if (!citas.length) return cabecera + '<div class="vacio">No hay citas activas para recordar</div>';

    return cabecera + citas.map(c => `
        <div class="tarjeta">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-hora">${_hora12Cita(c.hora_inicio)}</div>
                    <div class="tarjeta-titulo">${esc(c.cliente_nombre)}</div>
                    <div class="tarjeta-detalle">${esc(c.servicio)} · ${esc(c.prestador)}</div>
                    <div class="tarjeta-detalle">Destino +52 ${esc(c.cliente_telefono)}</div>
                </div>
                ${c.recordatorio_enviado ? '<span class="chip chip-completada"><i class="bi bi-check2-circle" aria-hidden="true"></i> Marcado manualmente</span>' : ""}
            </div>
            <div class="acciones">
                <a class="btn ${c.recordatorio_enviado ? "btn-outline-success" : "btn-success"}"
                   href="${esc(c.whatsapp_url)}" target="_blank" rel="noopener">
                    <i class="bi bi-whatsapp" aria-hidden="true"></i> Abrir WhatsApp
                </a>
                ${c.recordatorio_enviado ? "" : `<button type="button" class="btn btn-outline-dark"
                    data-panel-action="recordatorio-marcar-enviado" data-id="${c.id}">Marcar como enviado</button>`}
            </div>
        </div>`).join("");
}

async function marcarEnviado(id, boton) {
    const cita = _citasRecordatorios.find(c => c.id === id);
    if (!cita || cita.recordatorio_enviado || boton.disabled) return;
    boton.disabled = true;
    try {
        await api(`/panel/recordatorios/${id}/enviado`, "PUT", { fecha: _recFecha, hora: cita.hora_inicio, ...(cita.token ? { token_actual: cita.token } : {}) });
        mostrarToast("Marcado manualmente. Entrega sin confirmar.");
        await cargarRecordatorios(_recOffset, true);
    } catch (e) {
        mostrarToast(e.message, true);
        if (e.status === 409) await cargarRecordatorios(_recOffset, true);
    } finally {
        boton.disabled = false;
    }
}