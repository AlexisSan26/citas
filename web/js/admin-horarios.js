// Superadmin: horario de una persona. Usa el mismo editor que el panel del dueño (horarios.js);
// aquí solo cambian la ventana y la ruta donde se guarda.
let _horRuta = null;   // ruta del horario abierto; sirve para descartar respuestas viejas

async function abrirHorario(id) {
    const ruta = `${_rutaCat()}/prestadores/${id}/horarios`;
    _horRuta = ruta;
    $("hor-nombre").textContent = _catalogo.prestadores.find(p => p.id === id).nombre;
    $("horarios-semana").innerHTML = '<div class="small text-muted">Cargando…</div>';
    $("btn-horario").disabled = true;   // si no carga, no se puede guardar y borrar lo que había
    abrirModal("modal-horario");
    try {
        const filas = await api(ruta);
        if (ruta !== _horRuta) return;
        _horServidor = JSON.stringify(filas);
        _horario = {};
        filas.forEach(f => (_horario[f.dia_semana] ||= []).push({ ini: f.hora_inicio, fin: f.hora_fin }));
        _separarHorario();
        _pintarHorarios();
        $("btn-horario").disabled = false;
    } catch (e) {
        if (ruta !== _horRuta) return;
        $("horarios-semana").innerHTML = `<div class="small text-danger">${esc(e.message)}</div>`;
    }
}

async function guardarHorario() {
    _armarHorario();
    const error = _validarHorario();
    if (error) { mostrarToast(error, true); return; }
    const rangos = Object.entries(_horario).flatMap(([d, turnos]) =>
        turnos.map(t => ({ dia_semana: Number(d), hora_inicio: t.ini, hora_fin: t.fin })));
    $("btn-horario").disabled = true;
    const sesion = tokenAdmin;
    const ventana = dialogosAdmin.at(-1);
    const ruta = _horRuta;
    const negocio = _catNegocio.id;
    try {
        const r = await api(ruta, "PUT", { rangos, version_esperada: JSON.parse(_horServidor) });   // el servidor revisa que no se encimen
        if (tokenAdmin !== sesion) return;
        mostrarToast(r.mensaje);
        if (ruta !== _horRuta || negocio !== _catNegocio.id || !dialogosAdmin.includes(ventana)) return;
        cerrarModal("modal-horario");
        mostrarConflictosAdmin(r.cantidad_conflictos);
    } catch (e) {
        if (tokenAdmin === sesion) mostrarToast(e.message, true);
    } finally {
        if (dialogosAdmin.includes(ventana)) $("btn-horario").disabled = false;
    }
}
