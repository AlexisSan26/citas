// Pantalla de horarios: la semana de un prestador. Un día sin turnos = descansa.
// Se permiten turnos partidos (ej. 10:00–14:00 y 16:00–20:00).
const NOMBRES_DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];  // 0 = lunes, como en el servidor
const TURNO_NUEVO = { ini: "10:00", fin: "20:00" };

let _horario = {};   // { 0: [{ini, fin}, ...], 1: [...], ... }
let _horReq = 0;     // descarta respuestas viejas si cambian de prestador rápido

async function abrirHorarios() {
    const sel = document.getElementById("horarios-prestador");
    const elegido = sel.value;
    try {
        const prestadores = await api("/panel/prestadores");
        if (!prestadores.length) {
            sel.innerHTML = "";
            document.getElementById("horarios-semana").innerHTML =
                '<div class="vacio">Primero crea un prestador en la pantalla Prestadores.</div>';
            document.getElementById("btn-guardar-horarios").classList.add("oculto");
            return;
        }
        sel.innerHTML = prestadores.map(p =>
            `<option value="${p.id}">${esc(p.nombre)}${p.activo ? "" : " (inactivo)"}</option>`).join("");
        if (elegido && prestadores.some(p => String(p.id) === elegido)) sel.value = elegido;
        document.getElementById("btn-guardar-horarios").classList.remove("oculto");
        cargarHorarios();
    } catch (e) {
        document.getElementById("horarios-semana").innerHTML = `<div class="vacio">${esc(e.message)}</div>`;
    }
}

async function cargarHorarios() {
    const id = document.getElementById("horarios-prestador").value;
    if (!id) return;
    const peticion = ++_horReq;
    const cont = document.getElementById("horarios-semana");
    cont.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const filas = await api(`/panel/prestadores/${id}/horarios`);
        if (peticion !== _horReq) return;
        _horario = {};
        filas.forEach(f => (_horario[f.dia_semana] ||= []).push({ ini: f.hora_inicio, fin: f.hora_fin }));
        _pintarHorarios();
    } catch (e) {
        if (peticion !== _horReq) return;
        cont.innerHTML = `<div class="vacio">${esc(e.message)}</div>`;
    }
}

function _pintarHorarios() {
    const copiar = `<button class="btn btn-outline-dark btn-sm w-100 mb-3" onclick="igualarAlLunes()">Copiar el lunes a todos los días</button>`;
    document.getElementById("horarios-semana").innerHTML = copiar + NOMBRES_DIAS.map((nombre, d) => {
        const rangos = _horario[d] || [];
        const trabaja = rangos.length > 0;
        return `
        <div class="dia-horario">
            <div class="dia-cabecera">
                <strong>${nombre}</strong>
                <div class="form-check form-switch m-0">
                    <input class="form-check-input" type="checkbox" role="switch" id="hor-dia-${d}"
                           ${trabaja ? "checked" : ""} onchange="alternarDia(${d}, this.checked)">
                    <label class="form-check-label small" for="hor-dia-${d}">${trabaja ? "Trabaja" : "Descansa"}</label>
                </div>
            </div>
            ${rangos.map((r, i) => `
            <div class="rango">
                <input type="time" class="form-control" value="${esc(r.ini)}" aria-label="Entrada"
                       onchange="cambiarTurno(${d}, ${i}, 'ini', this.value)">
                <span>a</span>
                <input type="time" class="form-control" value="${esc(r.fin)}" aria-label="Salida"
                       onchange="cambiarTurno(${d}, ${i}, 'fin', this.value)">
                ${rangos.length > 1 ? `<button class="btn btn-outline-danger btn-sm" aria-label="Quitar turno" onclick="quitarTurno(${d}, ${i})">✕</button>` : ""}
            </div>`).join("")}
            ${trabaja ? `<button class="btn btn-link btn-sm p-0 mt-2" onclick="agregarTurno(${d})">+ Agregar turno (horario partido)</button>` : ""}
        </div>`;
    }).join("");
}

function alternarDia(dia, trabaja) {
    _horario[dia] = trabaja ? [{ ...TURNO_NUEVO }] : [];
    _pintarHorarios();
}

function cambiarTurno(dia, i, campo, valor) {   // no repinta: así el campo no pierde el foco
    _horario[dia][i][campo] = valor;
}

function agregarTurno(dia) {
    const ultimo = _horario[dia][_horario[dia].length - 1];
    const [h, m] = ultimo.fin.split(":").map(Number);
    if (h >= 23) { mostrarToast("No hay espacio para otro turno ese día", true); return; }
    // el turno nuevo arranca dos horas después del anterior (si cabe) y dura hasta 4 horas
    const hIni = h + 2 <= 21 ? h + 2 : h;
    const hFin = Math.min(hIni + 4, 23);
    const hhmm = hora => `${String(hora).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
    _horario[dia].push({ ini: hhmm(hIni), fin: hhmm(hFin) });
    _pintarHorarios();
}

function quitarTurno(dia, i) {
    _horario[dia].splice(i, 1);
    _pintarHorarios();
}

function igualarAlLunes() {
    if (!confirm("¿Copiar el horario del lunes a todos los días? Reemplaza lo que hay en los demás días.")) return;
    const lunes = _horario[0] || [];
    for (let d = 1; d < 7; d++) _horario[d] = lunes.map(r => ({ ...r }));
    _pintarHorarios();
}

function _validarHorario() {
    for (let d = 0; d < 7; d++) {
        const rangos = (_horario[d] || []).map(r => ({ ...r })).sort((a, b) => a.ini.localeCompare(b.ini));
        for (const r of rangos) {
            if (!r.ini || !r.fin) return `${NOMBRES_DIAS[d]}: completa la hora de entrada y la de salida.`;
            if (r.fin <= r.ini) return `${NOMBRES_DIAS[d]}: la salida debe ser después de la entrada.`;
        }
        for (let i = 1; i < rangos.length; i++) {
            if (rangos[i - 1].fin > rangos[i].ini) return `${NOMBRES_DIAS[d]}: los turnos se enciman.`;
        }
    }
    return null;
}

async function guardarHorarios() {
    const id = document.getElementById("horarios-prestador").value;
    if (!id) return;
    const error = _validarHorario();
    if (error) { mostrarToast(error, true); return; }

    const rangos = [];
    for (let d = 0; d < 7; d++) {
        (_horario[d] || []).forEach(r => rangos.push({ dia_semana: d, hora_inicio: r.ini, hora_fin: r.fin }));
    }
    const boton = document.getElementById("btn-guardar-horarios");
    boton.disabled = true;
    try {
        await api(`/panel/prestadores/${id}/horarios`, "PUT", rangos);
        mostrarToast("Horario guardado. Las citas ya agendadas no cambian");
    } catch (e) {
        mostrarToast(e.message, true);
    } finally {
        boton.disabled = false;
    }
}
