// Ventana para anotar una cita nueva o cambiar de hora una existente.
let _citaMover = null;   // null = cita nueva
let _srvCita = [];
let _prestCita = [];
let _horasCitaReq = 0;

const _campo = id => document.getElementById(id);

function _prepararVentana(titulo, fecha) {
    _campo("cit-titulo").textContent = titulo;
    _campo("cit-datos").classList.toggle("oculto", !!_citaMover);
    _campo("cit-fecha").min = hoyMX();
    _campo("cit-fecha").max = sumarDias(hoyMX(), 60);
    _campo("cit-fecha").value = fecha > hoyMX() ? fecha : hoyMX();
    _campo("cit-msg").textContent = "";
    _campo("btn-guardar-cita").disabled = false;
    abrirModal("modal-cita");
}

async function abrirNuevaCita() {
    try {
        const [servicios, prestadores] = await Promise.all([api("/panel/servicios"), api("/panel/prestadores")]);
        _srvCita = servicios.filter(s => s.activo);
        _prestCita = prestadores.filter(p => p.activo);
    } catch (e) {
        mostrarToast(e.message, true);
        return;
    }
    _citaMover = null;
    _campo("cit-servicio").innerHTML = _srvCita.map(s => `<option value="${s.id}">${esc(s.nombre)} (${s.duracion_min} min)</option>`).join("");
    _campo("cit-nombre").value = _campo("cit-telefono").value = "";
    _prepararVentana("Nueva cita", _fechaAgenda());
    llenarPrestadoresCita();
}

function abrirMoverCita(id) {
    _citaMover = _citasAgenda.find(c => c.id === id);
    if (!_citaMover) return;
    _prepararVentana(`Mover cita de ${_citaMover.cliente_nombre}`, _citaMover.fecha);
    cargarHorasCita();
}

function llenarPrestadoresCita() {
    const servicio = Number(_campo("cit-servicio").value);
    _campo("cit-prestador").innerHTML = _prestCita.filter(p => p.servicio_ids.includes(servicio))
        .map(p => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("");
    cargarHorasCita();
}

async function cargarHorasCita() {
    const sel = _campo("cit-hora");
    const prestador = _citaMover ? _citaMover.prestador_id : _campo("cit-prestador").value;
    const servicio = _citaMover ? _citaMover.servicio_id : _campo("cit-servicio").value;
    const fecha = _campo("cit-fecha").value;
    const peticion = ++_horasCitaReq;
    sel.innerHTML = "";
    _campo("cit-msg").textContent = "";
    if (!prestador || !servicio || !fecha) {
        _campo("cit-msg").textContent = "Falta un servicio con prestador asignado, o el día.";
        return;
    }
    try {
        const extra = _citaMover ? `&cita_id=${_citaMover.id}` : "";
        const { horas } = await api(`/panel/horas_libres?prestador_id=${prestador}&servicio_id=${servicio}&fecha=${fecha}${extra}`);
        if (peticion !== _horasCitaReq) return;
        sel.innerHTML = horas.map(h => `<option value="${h}">${_hora12Cita(h)}</option>`).join("");
        if (!horas.length) _campo("cit-msg").textContent = "No hay horas libres ese día.";
    } catch (e) {
        if (peticion === _horasCitaReq) _campo("cit-msg").textContent = e.message;
    }
}

async function guardarCita() {
    const msg = _campo("cit-msg");
    const fecha = _campo("cit-fecha").value;
    const hora = _campo("cit-hora").value;
    const nombre = _campo("cit-nombre").value.trim();
    if (!hora) { msg.textContent = "Elige un día con horas libres."; return; }
    if (!_citaMover && nombre.length < 2) { msg.textContent = "Escribe el nombre del cliente."; return; }

    const boton = _campo("btn-guardar-cita");
    boton.disabled = true;
    try {
        if (_citaMover) {
            await api(`/panel/citas/${_citaMover.id}/reprogramar`, "PUT", { fecha, hora });
        } else {
            await api("/panel/citas", "POST", {
                prestador_id: Number(_campo("cit-prestador").value), servicio_id: Number(_campo("cit-servicio").value),
                fecha, hora, cliente_nombre: nombre, cliente_telefono: _campo("cit-telefono").value,
            });
        }
        cerrarModal("modal-cita");
        mostrarToast(_citaMover ? "Cita movida" : "Cita agendada");
        _campo("agenda-fecha").value = fecha;   // la agenda salta al día de la cita
        cargarAgenda();
        if (_citaMover && (_citaMover.fecha !== fecha || _citaMover.hora_inicio !== hora)) {
            ofrecerAvisoCliente("movida", _citaMover, { fecha, hora });   // si cambió la hora, avisar al cliente
        }
    } catch (e) {
        msg.textContent = e.message;
        boton.disabled = false;
    }
}