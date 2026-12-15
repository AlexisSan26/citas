// Superadmin: semana de un prestador. Un día sin turnos = descansa; puede haber turnos partidos.
// Usa api(), esc() y $ de admin.js, y _catalogo / _rutaCat() de admin-catalogo.js.
const DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];  // 0 = lunes

let _semana = [];      // 7 días, cada uno con su lista de turnos {ini, fin}
let _horRuta = null;   // ruta del horario abierto; sirve para descartar respuestas viejas

async function abrirHorario(id) {
    const ruta = `${_rutaCat()}/prestadores/${id}/horarios`;
    _horRuta = ruta;
    $("hor-nombre").textContent = _catalogo.prestadores.find(p => p.id === id).nombre;
    $("hor-semana").innerHTML = '<div class="small text-muted">Cargando…</div>';
    _habilitarHorario(false);   // si no carga, no se puede guardar y borrar lo que había
    abrirModal("modal-horario");
    try {
        const filas = await api(ruta);
        if (ruta !== _horRuta) return;
        _semana = DIAS_SEMANA.map((_, d) =>
            filas.filter(f => f.dia_semana === d).map(f => ({ ini: f.hora_inicio, fin: f.hora_fin })));
        pintarHorario();
        _habilitarHorario(true);
    } catch (e) {
        if (ruta !== _horRuta) return;
        $("hor-semana").innerHTML = `<div class="small text-danger">${esc(e.message)}</div>`;
    }
}

function _habilitarHorario(si) {
    $("btn-horario").disabled = !si;
    $("btn-copiar-lunes").disabled = !si;
}

function _campoHora(d, i, campo, valor) {
    return `<input type="time" class="form-control" value="${esc(valor)}" aria-label="${campo === "ini" ? "Entrada" : "Salida"}"
                   onchange="_semana[${d}][${i}].${campo} = this.value">`;
}

function pintarHorario() {
    $("hor-semana").innerHTML = DIAS_SEMANA.map((nombre, d) => `
        <div class="border-bottom py-2">
            <div class="d-flex justify-content-between align-items-center">
                <strong>${nombre}</strong>
                <button type="button" class="btn btn-link btn-sm p-0" onclick="agregarTurno(${d})">+ Turno</button>
            </div>
            ${_semana[d].map((t, i) => `
            <div class="d-flex align-items-center gap-2 mt-1">
                ${_campoHora(d, i, "ini", t.ini)}<span>a</span>${_campoHora(d, i, "fin", t.fin)}
                <button type="button" class="btn btn-outline-danger btn-sm" aria-label="Quitar turno" onclick="quitarTurno(${d}, ${i})">✕</button>
            </div>`).join("") || '<div class="small text-muted">Descansa</div>'}
        </div>`).join("");
}

// El primer turno llega con un horario típico; el segundo queda vacío para escribirlo.
function agregarTurno(d) {
    _semana[d].push(_semana[d].length ? { ini: "", fin: "" } : { ini: "10:00", fin: "20:00" });
    pintarHorario();
}

function quitarTurno(d, i) {
    _semana[d].splice(i, 1);
    pintarHorario();
}

function copiarLunes() {
    if (!confirm("¿Copiar el horario del lunes a todos los días?")) return;
    _semana = _semana.map(() => _semana[0].map(t => ({ ...t })));
    pintarHorario();
}

async function guardarHorario() {
    const rangos = _semana.flatMap((turnos, d) =>
        turnos.map(t => ({ dia_semana: d, hora_inicio: t.ini, hora_fin: t.fin })));
    if (rangos.some(r => !r.hora_inicio || !r.hora_fin)) {
        mostrarToast("Completa la entrada y la salida de cada turno", true);
        return;
    }
    _habilitarHorario(false);
    try {
        const r = await api(_horRuta, "PUT", rangos);   // el servidor revisa que no se encimen
        mostrarToast(r.mensaje);
        cerrarModal("modal-horario");
    } catch (e) {
        mostrarToast(e.message, true);
    } finally {
        _habilitarHorario(true);
    }
}