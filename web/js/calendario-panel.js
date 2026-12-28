// Calendario del panel y acceso a la disponibilidad del servicio elegido.
let _mesAgenda = null;
let _serviciosLibres = [];
let _equipoLibre = [];
let _horasLibresReq = 0;
let _lecturaHoras = null;

function horaLecturaAgenda(fecha) {
    return fecha.toLocaleTimeString("en-GB", {
        timeZone: "America/Mexico_City", hour: "2-digit", minute: "2-digit", hour12: false,
    });
}

function limpiarHorasAgenda() {
    ++_horasLibresReq;
    _lecturaHoras = null;
    document.getElementById("agenda-horas-libres").replaceChildren();
    document.getElementById("agenda-horas-reintentar").hidden = true;
    document.getElementById("agenda-horas-estado").textContent = "";
}

function serviciosReservablesPanel(servicios) {
    const activos = servicios.filter(s => s.activo);
    const principales = new Set(activos.filter(s => s.padre_id === null).map(s => s.id));
    const conVariantes = new Set(activos.filter(s => principales.has(s.padre_id)).map(s => s.padre_id));
    return activos.filter(s => s.padre_id === null ? !conVariantes.has(s.id) : principales.has(s.padre_id));
}

function prestaServicioPanel(persona, servicio) {
    return persona.servicio_ids.includes(servicio.id)
        || persona.servicio_ids.includes(servicio.padre_id);
}

function _inicioMesAgenda(fecha, desplazamiento = 0) {
    const d = new Date(fecha + "T12:00:00Z");
    d.setUTCDate(1);
    d.setUTCMonth(d.getUTCMonth() + desplazamiento);
    return d.toISOString().slice(0, 10);
}

function pintarCalendarioAgenda(fecha, mes = _inicioMesAgenda(fecha)) {
    _mesAgenda = mes;
    const dias = document.getElementById("agenda-dias");
    const inicio = new Date(mes + "T12:00:00Z");
    const titulo = inicio.toLocaleDateString("es-MX", { month: "long", year: "numeric", timeZone: "UTC" });
    document.getElementById("agenda-cal-titulo").textContent = titulo.charAt(0).toUpperCase() + titulo.slice(1);
    const huecos = (inicio.getUTCDay() + 6) % 7;
    const cantidad = Number(sumarDias(_inicioMesAgenda(mes, 1), -1).slice(-2));
    const hoy = hoyMX();
    dias.innerHTML = '<span aria-hidden="true"></span>'.repeat(huecos) + Array.from({ length: cantidad }, (_, i) => {
        const dia = sumarDias(mes, i);
        return `<button type="button" class="agenda-cal-dia" data-panel-action="agenda-ir-dia" data-fecha="${dia}"
                    aria-label="${esc(fechaLarga(dia))}" aria-pressed="${dia === fecha}"${dia === hoy ? ' aria-current="date"' : ""}>${i + 1}</button>`;
    }).join("");
}

function alternarCalendarioAgenda(abrir = false, enfocar = true) {
    const boton = document.getElementById("agenda-plegar");
    const calendario = document.getElementById("agenda-calendario");
    calendario.classList.toggle("desplegado", abrir);
    boton.setAttribute("aria-expanded", String(abrir));
    if (enfocar) {
        const seleccionado = calendario.querySelector('[aria-pressed="true"]') || calendario.querySelector("button");
        (abrir ? seleccionado : boton).focus();
    }
}

document.addEventListener("keydown", e => {
    if (e.key === "Escape" && e.target.closest("#agenda-calendario.desplegado")) alternarCalendarioAgenda();
});

function moverMesAgenda(paso) {
    pintarCalendarioAgenda(_fechaAgenda(), _inicioMesAgenda(_mesAgenda || _fechaAgenda(), paso));
}

function configurarDisponibilidadAgenda(servicios, prestadores) {
    _equipoLibre = prestadores.filter(p => p.activo);
    _serviciosLibres = serviciosReservablesPanel(servicios);
    const selector = document.getElementById("agenda-servicio-libre");
    const anterior = selector.value;
    selector.innerHTML = _serviciosLibres.map(s =>
        `<option value="${s.id}">${esc(s.nombre)} · ${s.duracion_min} min</option>`).join("");
    if (_serviciosLibres.some(s => String(s.id) === anterior)) selector.value = anterior;
    elegirServicioLibreAgenda();
}

function elegirServicioLibreAgenda(preferido = "") {
    const servicio = _serviciosLibres.find(s => String(s.id) === document.getElementById("agenda-servicio-libre").value);
    const selector = document.getElementById("agenda-persona-libre");
    const anterior = preferido || selector.value || document.getElementById("agenda-prestador").value;
    const personas = servicio ? _equipoLibre.filter(p => prestaServicioPanel(p, servicio)) : [];
    selector.innerHTML = personas.map(p => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("");
    if (personas.some(p => String(p.id) === anterior)) selector.value = anterior;
    cargarHorasLibresAgenda();
}

async function cargarHorasLibresAgenda({ silencioso = false } = {}) {
    const estado = document.getElementById("agenda-horas-estado");
    const lista = document.getElementById("agenda-horas-libres");
    const fecha = _fechaAgenda();
    const servicio = document.getElementById("agenda-servicio-libre").value;
    const persona = document.getElementById("agenda-persona-libre").value;
    const reintentar = document.getElementById("agenda-horas-reintentar");
    const seleccion = [fecha, servicio, persona].join("/");
    if (!silencioso || seleccion !== _lecturaHoras?.seleccion || fecha < hoyMX()) limpiarHorasAgenda();
    const peticion = ++_horasLibresReq;
    if (!servicio || !persona || fecha < hoyMX()) {
        estado.textContent = fecha < hoyMX() ? "La fecha ya pasó."
            : !servicio ? "Agrega un servicio activo para consultar horarios."
            : "No hay profesionales asignados a este servicio.";
        return;
    }
    if (!silencioso) estado.textContent = "Consultando horarios…";
    try {
        const params = new URLSearchParams({ fecha, servicio_id: servicio, prestador_id: persona });
        const { horas } = await api(`/panel/horas_libres?${params}`);
        if (peticion !== _horasLibresReq) return;
        reintentar.hidden = true;
        _lecturaHoras = { seleccion, horas, hora: horaLecturaAgenda(new Date()) };
        estado.textContent = (horas.length
            ? `${horas.length} ${horas.length === 1 ? "hora disponible" : "horas disponibles"}`
            : "Sin horarios libres") + " · Consulta de las " + _lecturaHoras.hora;
        const foco = document.activeElement?.closest("#agenda-horas-libres") && document.activeElement.dataset.hora;
        const contenido = horas.map(h => `<button type="button" class="agenda-hora-libre"
            data-panel-action="agenda-reservar-hora" data-hora="${esc(h)}">${esc(_hora12Cita(h))}</button>`).join("");
        if (lista.innerHTML !== contenido) {
            lista.innerHTML = contenido;
            if (foco) (lista.querySelector(`[data-hora="${foco}"]`) ||
                document.getElementById("agenda-persona-libre")).focus({ preventScroll: true });
        }
    } catch (e) {
        if (peticion !== _horasLibresReq) return;
        const conFoco = lista.contains(document.activeElement);
        lista.replaceChildren();
        if (_lecturaHoras) _lecturaHoras.horas = [];
        estado.textContent = "No se pudieron actualizar los horarios. " +
            (_lecturaHoras ? "Última consulta a las " + _lecturaHoras.hora + "." : e.message);
        reintentar.hidden = false;
        if (conFoco) reintentar.focus({ preventScroll: true });
    }
}

function reservarHoraAgenda(hora) {
    const servicio = Number(document.getElementById("agenda-servicio-libre").value);
    const prestador = Number(document.getElementById("agenda-persona-libre").value);
    if (_lecturaHoras?.seleccion !== [_fechaAgenda(), servicio, prestador].join("/") ||
        !_lecturaHoras.horas.includes(hora)) return;
    if (servicio && prestador) abrirNuevaCita({ servicio, prestador, hora, fecha: _fechaAgenda() });
}
