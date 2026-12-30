// Pantalla de horarios: la semana de un prestador. Un día sin turnos = descansa.
// Se llena en orden: qué días trabaja, a qué hora (con descansos) y, si hace falta, los días con otro horario.
const NOMBRES_DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];  // 0 = lunes, como en el servidor
const TURNO_NUEVO = { ini: "10:00", fin: "20:00" };

let _horario = {};   // { 0: [{ini, fin}, ...], 1: [...], ... }
let _horReq = 0;     // descarta respuestas viejas si cambian de prestador rápido
let _dias = [];      // ¿trabaja ese día?
let _general = [];   // horario normal
let _propios = {};   // días con un horario distinto: { 5: [{ini, fin}], ... }
let _horPreseleccion = "";   // persona elegida con el botón «Horario» de «Mi equipo»

let _horEditando = "";
let _horServidor = null;
let _horGuardado = null;
let _horGuardando = false;

function _firmaHorario() {
    _armarHorario();
    return JSON.stringify(_horario);
}

function hayCambiosHorarios() {
    return _horGuardado !== null && _firmaHorario() !== _horGuardado;
}

async function abrirHorarios() {
    const sesion = sesionCachePanel;
    const sel = document.getElementById("horarios-prestador");
    const preseleccion = _horPreseleccion;
    const elegido = preseleccion || sel.value;
    _horPreseleccion = "";
    let pintados, semana;
    const pintar = prestadores => {
        const pintadosAntes = pintados;
        pintados = prestadores;
        const anterior = sel.value;
        // Mantén seleccionada a la persona que se está editando durante el refresco.
        if (hayCambiosHorarios() && !prestadores.some(p => String(p.id) === _horEditando)) return;
        sel.innerHTML = prestadores.map(p =>
            `<option value="${p.id}">${esc(p.nombre)}${p.activo ? "" : " (inactivo)"}</option>`).join("");
        const preferido = preseleccion && !pintadosAntes ? elegido : anterior || elegido;
        if (prestadores.some(p => String(p.id) === preferido)) sel.value = preferido;
        const boton = document.getElementById("btn-guardar-horarios");
        boton.classList.toggle("oculto", !sel.value);
        if (!sel.value) {
            ++_horReq;
            _horEditando = "";
            _horGuardado = _horServidor = null;
            document.getElementById("horarios-semana").innerHTML =
                '<div class="vacio">Primero agrega a alguien en la pantalla «Mi equipo».</div>';
        } else if (!anterior || sel.value !== _horEditando || !hayCambiosHorarios()) {
            semana = cargarHorarios();
        }
    };
    if (!pintarCachePanel(["/panel/prestadores"], pintar) && !hayCambiosHorarios()) {
        document.getElementById("btn-guardar-horarios").disabled = true;
        document.getElementById("horarios-semana").textContent = "Cargando…";
    }
    try {
        const prestadores = await leerCachePanel("/panel/prestadores");
        if (!cachePanelVigente(sesion) || document.body.dataset.pantalla !== "horarios") return;
        if (!pintados || JSON.stringify(pintados) !== JSON.stringify(prestadores)) pintar(prestadores);
    } catch (e) {
        if (!pintados && cachePanelVigente(sesion)) {
            if (sesion.arrancando) throw e;
            document.getElementById("horarios-semana").textContent = e.message;
        }
    }
    return semana;
}

async function cargarHorarios() {
    const sel = document.getElementById("horarios-prestador");
    const id = sel.value;
    if (!id || _horGuardando) return;
    if (id !== _horEditando && hayCambiosHorarios()) {
        // Mientras se decide, el selector sigue correspondiendo al borrador visible.
        sel.value = _horEditando;
        const vigente = contextoDialogo(() => [_horReq, _horEditando, sel.value, _horGuardado, _firmaHorario()]);
        if (!await pedirDecision({ titulo: "Cambios sin guardar en Horarios", accion: "Cambiar sin guardar",
            mensaje: "Si cambias de persona, perderás los cambios de este horario.", peligro: true, vigente, origen: sel })
            || !vigente() || _horGuardando || ![...sel.options].some(o => o.value === id)) return;
        sel.value = id;
    }
    if (id !== _horEditando) {
        _horGuardado = _horServidor = null;
        document.getElementById("hor-aviso").innerHTML = "";
    }
    _horEditando = id;
    const sesion = sesionCachePanel;
    const peticion = ++_horReq;
    const vigente = () => peticion === _horReq && cachePanelVigente(sesion) && document.body.dataset.pantalla === "horarios";
    const cont = document.getElementById("horarios-semana");
    const boton = document.getElementById("btn-guardar-horarios");
    boton.disabled = true;
    const pintar = filas => {
        if (hayCambiosHorarios()) return;
        _horario = {};
        filas.forEach(f => (_horario[f.dia_semana] ||= []).push({ ini: f.hora_inicio, fin: f.hora_fin }));
        _separarHorario();
        _horGuardado = _firmaHorario();
        _horServidor = JSON.stringify(filas);
        _pintarHorarios();
    };
    const ruta = `/panel/prestadores/${id}/horarios`;
    const guardado = pintarCachePanel([ruta], pintar);
    if (!guardado && !_horServidor) cont.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const filas = await leerCachePanel(ruta, { forzar: true });
        if (!vigente()) return;
        if (!guardado || _horServidor !== JSON.stringify(filas)) pintar(filas);
        boton.disabled = false;
    } catch (e) {
        if (!vigente()) return;
        if (guardado || _horServidor) mostrarToast(e.message, true);
        else if (sesion.arrancando) throw e;
        else cont.textContent = e.message;
    }
}

// El horario que más se repite es el «normal»; los días que no coinciden quedan como distintos.
function _separarHorario() {
    const cuenta = {};
    _dias = NOMBRES_DIAS.map((_, d) => !!_horario[d]);
    Object.values(_horario).forEach(t => (cuenta[JSON.stringify(t)] = (cuenta[JSON.stringify(t)] || 0) + 1));
    const comun = Object.keys(cuenta).sort((a, b) => cuenta[b] - cuenta[a])[0];
    _general = comun ? JSON.parse(comun) : [{ ...TURNO_NUEVO }];
    _propios = {};
    Object.entries(_horario).forEach(([d, t]) => { if (JSON.stringify(t) !== comun) _propios[d] = t; });
}

function _armarHorario() {   // lo de la pantalla -> la semana que se guarda
    _horario = {};
    _dias.forEach((trabaja, d) => { if (trabaja) _horario[d] = (_propios[d] || _general).map(r => ({ ...r })); });
}

function _turnos(clave) { return clave === "g" ? _general : _propios[clave]; }

function _hora12(hhmm) {
    return hora12(hhmm, true);
}

function _resumenHorario() {   // junta los días seguidos con el mismo horario
    _armarHorario();
    const grupos = [];
    NOMBRES_DIAS.forEach((nombre, d) => {
        const texto = (_horario[d] || []).map(r => `${_hora12(r.ini)} a ${_hora12(r.fin)}`).join(" y ") || "Descansa";
        const ultimo = grupos[grupos.length - 1];
        if (ultimo && ultimo.texto === texto) ultimo.fin = nombre;
        else grupos.push({ ini: nombre, fin: nombre, texto });
    });
    return grupos.map(g => `<div><strong>${g.ini === g.fin ? g.ini : `${g.ini} a ${g.fin.toLowerCase()}`}:</strong> ${g.texto}</div>`).join("");
}

function _campoHora(clave, i, campo, etiqueta) {
    return `<label class="hor-campo"><span>${etiqueta}</span>
        <input type="time" class="form-control" value="${esc(_turnos(clave)[i][campo])}"
               data-panel-change="horario-turno" data-clave="${clave}" data-indice="${i}" data-campo="${campo}"></label>`;
}

// Entrada y salida; cada hueco entre dos turnos se muestra como un descanso.
function _editorHorario(clave) {
    const t = _turnos(clave);
    const descansos = t.slice(1).map((_, i) => `
        <div class="hor-fila hor-descanso">
            ${_campoHora(clave, i, "fin", "Descansa de")}
            ${_campoHora(clave, i + 1, "ini", "Regresa a las")}
            <button type="button" class="btn btn-outline-danger btn-sm" aria-label="Quitar descanso" data-panel-action="horario-quitar-descanso" data-clave="${clave}" data-indice="${i}"><i class="bi bi-x-lg" aria-hidden="true"></i></button>
        </div>`).join("");
    return `
        <div class="hor-fila">
            ${_campoHora(clave, 0, "ini", "Entra")}
            ${_campoHora(clave, t.length - 1, "fin", "Sale")}
        </div>
        ${descansos}
        <button type="button" class="btn btn-link btn-sm p-0 mt-2" data-panel-action="horario-agregar-descanso" data-clave="${clave}">+ Agregar descanso (comida)</button>`;
}

function _pintarHorarios() {
    // Bajo el h1 del panel o dentro del diálogo h5 del superadmin.
    const titulo = document.getElementById("modal-horario") ? "h6" : "h2";
    const trabajados = NOMBRES_DIAS.map((_, d) => d).filter(d => _dias[d]);
    const chips = NOMBRES_DIAS.map((nombre, d) => `
        <button type="button" class="hor-chip ${_dias[d] ? "activo" : ""}" aria-pressed="${_dias[d]}"
                aria-label="${nombre}" data-panel-action="horario-alternar-dia" data-dia="${d}">${nombre.slice(0, 3)}</button>`).join("");
    const chipsDistintos = trabajados.map(d => `
        <button type="button" class="hor-chip ${_propios[d] ? "activo" : ""}" aria-pressed="${!!_propios[d]}"
                aria-label="${NOMBRES_DIAS[d]} tiene otro horario" data-panel-action="horario-alternar-distinto" data-dia="${d}" data-distinto="${!_propios[d]}">${NOMBRES_DIAS[d].slice(0, 3)}</button>`).join("");
    const distintos = trabajados.filter(d => _propios[d]).map(d => `
        <div class="hor-distinto"><div class="fw-bold mb-1">${NOMBRES_DIAS[d]}</div>${_editorHorario(String(d))}</div>`).join("");

    document.getElementById("horarios-semana").innerHTML = `
        <div class="card p-3 mb-3">
            <${titulo} class="h6 fw-bold">1. ¿Qué días trabaja?</${titulo}>
            <p class="small text-muted mb-2">Toca un día para marcarlo o quitarlo.</p>
            <div class="hor-chips">${chips}</div>
        </div>
        ${trabajados.length ? `
        <div class="card p-3 mb-3">
            <${titulo} class="h6 fw-bold">2. ¿En qué horario?</${titulo}>
            ${_editorHorario("g")}
        </div>
        <div class="card p-3 mb-3">
            <${titulo} class="h6 fw-bold">3. ¿Algún día es distinto?</${titulo}>
            <p class="small text-muted mb-2">Toca el día que tiene otro horario. Si no hay, déjalo así.</p>
            <div class="hor-chips mb-2">${chipsDistintos}</div>
            ${distintos}
        </div>` : ""}
        <div class="alert alert-secondary mb-0">
            <div class="fw-bold mb-1">Así queda la semana</div>
            <div id="hor-resumen">${_resumenHorario()}</div>
        </div>`;
}

// Los dos paneles renderizan los mismos controles del editor semanal.
function accionHorario(control) {
    switch (control.dataset.panelAction) {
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
    }
}

function editarHora(control) {
    const { clave, campo } = control.dataset;
    const indice = Number(control.dataset.indice);
    if (/^(g|[0-6])$/.test(clave) && Number.isInteger(indice) && indice >= 0 && ["ini", "fin"].includes(campo)) {
        cambiarTurno(clave, indice, campo, control.value);
    }
}

function alternarDia(dia) {
    _dias[dia] = !_dias[dia];
    if (!_dias[dia]) delete _propios[dia];
    _pintarHorarios();
}

function alternarDistinto(dia, distinto) {
    if (distinto) _propios[dia] = _general.map(r => ({ ...r }));
    else delete _propios[dia];
    _pintarHorarios();
}

function cambiarTurno(clave, i, campo, valor) {   // solo repinta el resumen: así el campo no pierde el foco
    _turnos(clave)[i][campo] = valor;
    document.getElementById("hor-resumen").innerHTML = _resumenHorario();
}

// El descanso se abre a la mitad del último turno y dura una hora.
function agregarDescanso(clave) {
    const t = _turnos(clave);
    const ultimo = t[t.length - 1];
    const [hIni, hFin] = [ultimo.ini, ultimo.fin].map(h => parseInt(h, 10));
    const h = Math.floor((hIni + hFin) / 2);
    if (!(h > hIni && h + 1 < hFin)) { mostrarToast("No hay espacio para un descanso en ese horario", true); return; }
    const hhmm = hora => `${String(hora).padStart(2, "0")}:00`;
    t.push({ ini: hhmm(h + 1), fin: ultimo.fin });
    ultimo.fin = hhmm(h);
    _pintarHorarios();
}

function quitarDescanso(clave, i) {   // une el turno de antes con el de después
    const t = _turnos(clave);
    t[i].fin = t[i + 1].fin;
    t.splice(i + 1, 1);
    _pintarHorarios();
}

function _validarHorario() {
    for (let d = 0; d < 7; d++) {
        const rangos = (_horario[d] || []).map(r => ({ ...r })).sort((a, b) => a.ini.localeCompare(b.ini));
        for (const r of rangos) {
            if (!r.ini || !r.fin) return `${NOMBRES_DIAS[d]}: completa la hora de entrada y la de salida.`;
            if (r.fin <= r.ini) return `${NOMBRES_DIAS[d]}: revisa el orden de las horas (entrada, descanso y salida).`;
        }
        for (let i = 1; i < rangos.length; i++) {
            if (rangos[i - 1].fin > rangos[i].ini) return `${NOMBRES_DIAS[d]}: los turnos se enciman.`;
        }
    }
    return null;
}

async function guardarHorarios() {
    const sel = document.getElementById("horarios-prestador");
    const id = sel.value;
    const boton = document.getElementById("btn-guardar-horarios");
    if (!id || id !== _horEditando || boton.disabled || !_horServidor) return;
    const firma = _firmaHorario();
    const error = _validarHorario();
    if (error) { mostrarToast(error, true); return; }

    const rangos = [];
    for (let d = 0; d < 7; d++) {
        const turnos = [...(_horario[d] || [])].sort((a, b) => a.ini.localeCompare(b.ini));
        turnos.forEach(r => rangos.push({ dia_semana: d, hora_inicio: r.ini, hora_fin: r.fin }));
    }
    const sesion = sesionCachePanel;
    const req = _horReq;
    const ruta = `/panel/prestadores/${id}/horarios`;
    _horGuardando = sel.disabled = boton.disabled = true;
    try {
        const filas = await refrescarAntesDeGuardarPanel(ruta, sesion);
        if (!cachePanelVigente(sesion) || req !== _horReq || document.body.dataset.pantalla !== "horarios" || firma !== _firmaHorario()) return;
        if (JSON.stringify(filas) !== _horServidor) {
            throw new Error("El horario cambió en otro dispositivo. Conserva tus cambios y vuelve a abrir Horarios para cargar la versión actual.");
        }
        const r = await escribirPanel(ruta, "PUT", { rangos, version_esperada: JSON.parse(_horServidor) });
        if (!cachePanelVigente(sesion)) return;
        leerCachePanel(ruta).catch(() => {});
        mostrarToast("Horario guardado. Las citas ya agendadas no cambian");
        mostrarAfectadas(r.citas_en_conflicto,
            "Quedaron fuera del horario nuevo y no se cancelaron. Toca «Ver» para moverlas o cancelarlas.");
        if (req === _horReq) {
            _horGuardado = firma;
            _horServidor = JSON.stringify(rangos);
            _mostrarConflictos(r.citas_en_conflicto, "hor-aviso", "fuera del horario nuevo");
        }
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
    } finally {
        if (sesion === sesionCachePanel) _horGuardando = sel.disabled = boton.disabled = false;
    }
}
