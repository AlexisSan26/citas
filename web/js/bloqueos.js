// Pantalla de bloqueos: ausencias de un prestador ("el jueves salgo a las 7", vacaciones).
// Crear un bloqueo NO cancela citas: avisa cuáles quedan dentro y el dueño decide.
let _bloqueos = [];
let _bloqueosReq = 0;

function limpiarBloqueosPanel() {
    ++_bloqueosReq;
    _bloqueos = [];
    document.getElementById("bloq-motivo").value = "";
    for (const id of ["bloq-prestador", "bloq-resumen", "bloq-aviso", "bloqueos-lista", "hor-aviso"]) {
        document.getElementById(id).textContent = "";
    }
}

function _ahoraMX() {   // "AAAA-MM-DDTHH:MM" en hora de México
    return new Date().toLocaleString("sv-SE", { timeZone: zonaPanel() }).slice(0, 16).replace(" ", "T");
}

let _bloqTipo = "horas";   // "horas" | "dia" | "varios"

function _sugerirRangoBloqueo() {   // hoy, a partir de la siguiente hora (de noche, mañana a las 9)
    const ahora = _ahoraMX();
    const hora = parseInt(ahora.slice(11, 13), 10);
    const hoy = ahora.slice(0, 10);
    const dia = hora >= 22 ? sumarDias(hoy, 1) : hoy;
    const h = hora >= 22 ? 9 : hora + 1;
    const hh = n => `${String(n).padStart(2, "0")}:00`;
    ["bloq-dia", "bloq-hasta"].forEach(id => {
        document.getElementById(id).value = dia;
        document.getElementById(id).min = hoy;
    });
    document.getElementById("bloq-de").value = hh(h);
    document.getElementById("bloq-a").value = hh(h + 1);
}

function elegirTipoBloqueo(tipo) {
    _bloqTipo = tipo;
    document.querySelectorAll(".bloq-tipo").forEach(b => {
        b.classList.toggle("activo", b.dataset.tipo === tipo);
        b.setAttribute("aria-pressed", b.dataset.tipo === tipo);
    });
    document.getElementById("bloq-horas").classList.toggle("oculto", tipo !== "horas");
    document.getElementById("bloq-caja-hasta").classList.toggle("oculto", tipo !== "varios");
    document.getElementById("bloq-dia-etiqueta").textContent = tipo === "varios" ? "Primer día que falta" : "Día";
    pintarResumenBloqueo();
}

function diaRapido(dias) {   // botones «Hoy» y «Mañana»
    document.getElementById("bloq-dia").value = sumarDias(_ahoraMX().slice(0, 10), dias);
    pintarResumenBloqueo();
}

// Lo de la pantalla -> "AAAA-MM-DDTHH:MM" de inicio y fin, como los pide el servidor.
function _rangoBloqueo() {
    const v = id => document.getElementById(id).value;
    const dia = v("bloq-dia");
    const hasta = _bloqTipo === "varios" ? v("bloq-hasta") : dia;
    const [de, a] = _bloqTipo === "horas" ? [v("bloq-de"), v("bloq-a")] : ["00:00", "23:59"];
    if (!dia || !hasta || !de || !a) return null;
    return { inicio: `${dia}T${de}`, fin: `${hasta}T${a}` };
}

function pintarResumenBloqueo() {
    const caja = document.getElementById("bloq-resumen");
    const rango = _rangoBloqueo();
    const sel = document.getElementById("bloq-prestador");
    if (!rango || rango.fin <= rango.inicio) { caja.textContent = "Revisa las fechas y las horas: el final debe ser después del inicio."; return; }
    const nombre = sel.value ? sel.options[sel.selectedIndex].text : "Esta persona";
    caja.textContent = `${nombre} no recibirá citas: ${_cuando(rango.inicio, rango.fin)}.`;
}

async function abrirBloqueos() {
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return;
    document.getElementById("bloq-aviso").innerHTML = "";
    if (!document.getElementById("bloq-dia").value) _sugerirRangoBloqueo();
    const sel = document.getElementById("bloq-prestador");
    const pintar = datos => {
        const elegido = sel.value;
        const prestadores = datos.filter(p => p.activo);
        sel.innerHTML = prestadores.length
            ? prestadores.map(p => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("")
            : '<option value="">Primero agrega a alguien a tu equipo</option>';
        if (elegido && prestadores.some(p => String(p.id) === elegido)) sel.value = elegido;
        pintarResumenBloqueo();
    };
    const guardado = pintarCachePanel(["/panel/prestadores"], pintar);
    elegirTipoBloqueo(_bloqTipo);
    try {
        const [equipo] = await Promise.all([leerCachePanel("/panel/prestadores"), cargarBloqueos()]);
        if (cachePanelVigente(sesion)) pintar(equipo);
    } catch (e) {
        if (sesion.arrancando) throw e;
        if (!guardado && cachePanelVigente(sesion)) mostrarToast(e.message, true);
    }
}

async function cargarBloqueos() {
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return;
    const req = ++_bloqueosReq;
    const vigente = () => req === _bloqueosReq && cachePanelVigente(sesion);
    const lista = document.getElementById("bloqueos-lista");
    _bloqueos = [];
    lista.textContent = "Cargando…";
    try {
        const bloqueos = await api("/panel/bloqueos");
        if (!vigente()) return;
        _bloqueos = bloqueos;
        lista.innerHTML = _htmlBloqueos();
    } catch (e) {
        if (vigente() && sesion.arrancando) throw e;
        if (vigente()) lista.innerHTML = `<div class="vacio">${esc(e.message)}</div>`;
    }
}

const _mayusculaInicial = t => t.charAt(0).toUpperCase() + t.slice(1);

function _cuando(inicio, fin) {   // inicio y fin: "AAAA-MM-DDTHH:MM"
    const [diaIni, horaIni] = inicio.split("T");
    const [diaFin, horaFin] = fin.split("T");
    const completo = horaIni === "00:00" && horaFin === "23:59";
    if (diaIni === diaFin) return `${fechaLarga(diaIni)} · ${completo ? "todo el día" : `${_hora12Cita(horaIni)} a ${_hora12Cita(horaFin)}`}`;
    if (completo) return `del ${fechaLarga(diaIni)} al ${fechaLarga(diaFin)}`;
    return `${fechaLarga(diaIni)} ${_hora12Cita(horaIni)} → ${fechaLarga(diaFin)} ${_hora12Cita(horaFin)}`;
}

function _htmlBloqueos() {
    if (!_bloqueos.length) return '<div class="vacio">No hay días libres próximos</div>';
    return _bloqueos.map(b => `
        <div class="tarjeta">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-titulo">${esc(b.prestador)}</div>
                    <div class="tarjeta-detalle">${esc(_mayusculaInicial(_cuando(b.inicio, b.fin)))}</div>
                    ${b.motivo ? `<div class="tarjeta-detalle">${esc(b.motivo)}</div>` : ""}
                </div>
            </div>
            <div class="acciones">
                <button class="btn btn-outline-danger btn-sm" data-panel-action="bloqueo-quitar" data-id="${b.id}">Quitar</button>
            </div>
        </div>`).join("");
}

async function crearBloqueo(boton = document.querySelector('[data-panel-click="crear-bloqueo"]')) {
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return;
    const prestador_id = parseInt(document.getElementById("bloq-prestador").value, 10);
    const rango = _rangoBloqueo();
    const motivo = document.getElementById("bloq-motivo").value.trim();

    if (!prestador_id) { mostrarToast("Elige quién no va a estar", true); return; }
    if (!rango) { mostrarToast("Completa las fechas y las horas", true); return; }
    const { inicio, fin } = rango;
    if (fin <= inicio) { mostrarToast("El final debe ser después del inicio", true); return; }

    return guardarUnaVez(boton, async () => {
        try {
            const r = await api("/panel/bloqueos", "POST", { prestador_id, inicio, fin, motivo: motivo || null });
            if (!cachePanelVigente(sesion)) return;
            document.getElementById("bloq-motivo").value = "";
            _mostrarConflictos(r.citas_en_conflicto);
            mostrarToast("Día libre guardado");
            cargarBloqueos();
        } catch (e) {
            if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
        }
    });
}

function _mostrarConflictos(citas, avisoId = "bloq-aviso", motivo = "dentro de ese tiempo") {
    const aviso = document.getElementById(avisoId);
    if (!citas.length) { aviso.innerHTML = ""; return; }
    aviso.innerHTML = `
        <div class="alert alert-warning">
            <strong><i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i> ${citas.length === 1 ? "Hay 1 cita agendada" : `Hay ${citas.length} citas agendadas`} ${motivo}.</strong>
            No se cancelaron. Avisa al cliente o cancélalas en la Agenda:
            <ul class="mb-0 mt-2">${citas.map(c => `
                <li><span class="text-capitalize">${esc(fechaLarga(c.fecha))}</span> · ${_hora12Cita(c.hora_inicio)} ·
                    ${esc(c.cliente_nombre)}
                    ${c.cliente_telefono ? `· <a href="https://wa.me/52${esc(c.cliente_telefono)}" target="_blank" rel="noopener">WhatsApp +52 ${esc(c.cliente_telefono)}</a>` : ""}</li>`).join("")}
            </ul>
        </div>`;
}

async function quitarBloqueo(id, boton) {
    const bloqueo = _bloqueos.find(b => b.id === id);
    if (!bloqueo) return;
    const vigente = contextoDialogo(() => _bloqueos.find(b => b.id === id));
    if (!await pedirDecision({ origen: boton, titulo: "¿Quitar este día libre?", accion: "Quitar día libre", peligro: true, vigente,
        mensaje: `${bloqueo.prestador} · ${_cuando(bloqueo.inicio, bloqueo.fin)}\nEsas horas volverán a estar disponibles.` })
        || !vigente()) return;
    const sesion = sesionCachePanel;
    if (!cachePanelVigente(sesion)) return;
    return guardarUnaVez(boton, async () => {
        try {
            await api(`/panel/bloqueos/${id}`, "DELETE");
            if (cachePanelVigente(sesion)) mostrarToast("Día libre quitado");
        } catch (e) {
            if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
        }
        if (cachePanelVigente(sesion)) cargarBloqueos();
    });
}