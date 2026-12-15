// Pantalla de agenda: citas de un día, con acciones para el dueño.
let _agendaReq = 0;  // descarta respuestas viejas si el dueño cambia de día rápido
let _citasAgenda = [];  // las usa agendar.js para mover una cita

const ETIQUETA_ESTADO = { activa: "Activa", cancelada: "Cancelada", no_llego: "No llegó", completada: "Completada" };

function dinero(n) {  // también la usa servicios.js
    return Number(n).toLocaleString("es-MX", { style: "currency", currency: "MXN", minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

function _fechaAgenda() {
    return document.getElementById("agenda-fecha").value || hoyMX();
}

async function abrirAgenda() {
    const campo = document.getElementById("agenda-fecha");
    if (!campo.value) campo.value = hoyMX();
    await _llenarPrestadoresAgenda();
    cargarAgenda();
}

async function _llenarPrestadoresAgenda() {
    const sel = document.getElementById("agenda-prestador");
    const elegido = sel.value;
    try {
        const prestadores = await api("/panel/prestadores");
        sel.innerHTML = '<option value="">Todos los prestadores</option>' + prestadores.map(p =>
            `<option value="${p.id}">${esc(p.nombre)}${p.activo ? "" : " (inactivo)"}</option>`).join("");
        sel.value = elegido;
    } catch (e) { /* el filtro es opcional: la agenda se carga igual */ }
}

async function cargarAgenda() {
    const lista = document.getElementById("agenda-lista");
    const fecha = _fechaAgenda();
    const prestador = document.getElementById("agenda-prestador").value;
    const peticion = ++_agendaReq;
    lista.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}` + (prestador ? `&prestador_id=${prestador}` : ""));
        if (peticion !== _agendaReq) return;
        _citasAgenda = citas;
        lista.innerHTML = _htmlAgenda(fecha, citas);
    } catch (e) {
        if (peticion !== _agendaReq) return;
        lista.innerHTML = htmlEstadoError(e.message, "cargarAgenda()");
    }
}

function _htmlAgenda(fecha, citas) {
    const activas = citas.filter(c => c.estado === "activa").length;
    const cabecera = `<div class="text-muted mb-2 text-capitalize">${esc(fechaLarga(fecha))} · ${activas} ${activas === 1 ? "cita activa" : "citas activas"}</div>`;
    if (!citas.length) return cabecera + '<div class="vacio">No hay citas este día<br><button class="btn btn-outline-dark mt-3" onclick="moverDiaAgenda(1)">Ver el día siguiente</button></div>';

    return cabecera + citas.map(c => {
        const tel = esc(c.cliente_telefono);
        const telVisible = tel.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
        const acciones = c.estado !== "activa" ? _htmlCorregirEstado(c) : `
            <div class="acciones">
                <button class="btn btn-outline-dark btn-sm" onclick="abrirMoverCita(${c.id})">Cambiar hora</button>
                <button class="btn btn-outline-secondary btn-sm" onclick="cambiarEstadoCita(${c.id}, 'no_llego')">No llegó</button>
                <button class="btn btn-outline-success btn-sm" onclick="cambiarEstadoCita(${c.id}, 'completada')">Completada</button>
                <button class="btn btn-outline-danger btn-sm" onclick="cancelarCitaPanel(${c.id})">Cancelar</button>
            </div>`;
        return `
        <div class="tarjeta ${c.estado === "cancelada" ? "inactiva" : ""}">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-hora">${_hora12Cita(c.hora_inicio)} – ${_hora12Cita(c.hora_fin)}</div>
                    <div class="tarjeta-titulo">${esc(c.cliente_nombre)}</div>
                    <div class="tarjeta-detalle">${esc(c.servicio)} · ${esc(c.prestador)} · ${dinero(c.precio)}</div>
                    ${tel ? `<div class="tarjeta-detalle">📞 <a href="tel:+52${tel}">${telVisible}</a> ·
                        <a href="https://wa.me/52${tel}" target="_blank" rel="noopener">WhatsApp</a></div>` : ""}
                </div>
                <span class="chip chip-${esc(c.estado)}">${esc(ETIQUETA_ESTADO[c.estado] || c.estado)}</span>
            </div>${acciones}
        </div>`;
    }).join("");
}

// Una cita marcada por error se puede corregir entre «no llegó» y «completada» (no vuelve a activa).
function _htmlCorregirEstado(c) {
    if (c.estado === "no_llego") return `<div class="acciones"><button class="btn btn-outline-success btn-sm" onclick="cambiarEstadoCita(${c.id}, 'completada')">Corregir: sí asistió</button></div>`;
    if (c.estado === "completada") return `<div class="acciones"><button class="btn btn-outline-secondary btn-sm" onclick="cambiarEstadoCita(${c.id}, 'no_llego')">Corregir: no llegó</button></div>`;
    return "";
}

function moverDiaAgenda(dias) {
    document.getElementById("agenda-fecha").value = sumarDias(_fechaAgenda(), dias);
    cargarAgenda();
}

function hoyAgenda() {
    document.getElementById("agenda-fecha").value = hoyMX();
    cargarAgenda();
}

const MENSAJE_ESTADO = {
    no_llego: "Marcada como «no llegó»",
    completada: "Marcada como completada",
    cancelada: "Cita cancelada",
};

async function cambiarEstadoCita(id, estado) {
    const cita = _citasAgenda.find(c => c.id === id);   // para ofrecer avisar al cliente si se cancela
    if (estado === "no_llego" && !confirm(`¿Marcar a ${cita ? cita.cliente_nombre : "este cliente"} como «no llegó»? Después solo podrás cambiarla a «completada».`)) return;
    try {
        await api(`/panel/citas/${id}/estado`, "PUT", { estado });
        mostrarToast(MENSAJE_ESTADO[estado]);
        if (estado === "cancelada" && cita) ofrecerAvisoCliente("cancelada", cita);
    } catch (e) {
        mostrarToast(e.message, true);
    }
    cargarAgenda();
}

function cancelarCitaPanel(id) {
    if (!confirm("¿Cancelar esta cita? La hora quedará libre para otros clientes.")) return;
    cambiarEstadoCita(id, "cancelada");
}