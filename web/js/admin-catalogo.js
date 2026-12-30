// Superadmin: servicios y prestadores de un negocio. Usa api(), esc() y $ de admin.js.
let _catalogo = { servicios: [], prestadores: [] };
let _catNegocio = null;
let _srvId = null;   // null = se está agregando; con número = se está editando
let _preId = null;

const _rutaCat = () => `/admin/negocios/${_catNegocio.id}`;

async function abrirCatalogo(id) {
    _catNegocio = _buscar(id);
    mostrarConflictosAdmin(0);
    _catalogo = { servicios: [], prestadores: [] };
    $("cat-nombre").textContent = _catNegocio.nombre;
    pintarCatalogo();
    verSeccionCat("servicios");
    limpiarServicio();
    limpiarPrestador();
    abrirModal("modal-catalogo");
    await cargarCatalogo();
}

function verSeccionCat(cual) {
    ["servicios", "equipo"].forEach(s => $(`cat-sec-${s}`).classList.toggle("oculto", s !== cual));
    document.querySelectorAll("#modal-catalogo [data-seccion]").forEach(b => {
        b.classList.toggle("activo", b.dataset.seccion === cual);
        b.setAttribute("aria-selected", b.dataset.seccion === cual);
    });
}

async function cargarCatalogo() {
    const id = _catNegocio.id;
    try {
        const datos = await api(`/admin/negocios/${id}/catalogo`);
        if (id !== _catNegocio.id) return;   // ya se abrió otro negocio
        _catalogo = datos;
        pintarCatalogo();
        pintarCasillas(marcados());
    } catch (e) { mostrarToast(e.message, true); }
}

function _fila(titulo, detalle, activo, tipo, id, extra = "") {
    return `<div class="d-flex align-items-center gap-2 border-bottom py-2">
        <div class="flex-grow-1">
            <div>${esc(titulo)}${activo ? "" : ' <span class="chip chip-cancelada">Inactivo</span>'}</div>
            <div class="small text-muted">${esc(detalle)}</div>
        </div>
        ${extra}
        <button type="button" class="btn btn-sm btn-outline-dark" data-admin-action="${tipo}" data-id="${id}">Editar</button>
    </div>`;
}

function pintarCatalogo() {
    const { servicios, prestadores } = _catalogo;
    $("cat-servicios").innerHTML = servicios.map(s =>
        _fila(s.nombre, `${s.precio} · ${s.duracion_min} min`, s.activo, "editar-servicio", s.id)
    ).join("") || '<div class="small text-muted">Sin servicios.</div>';

    $("cat-prestadores").innerHTML = prestadores.map(p => {
        const hace = servicios.filter(s => p.servicio_ids.includes(s.id)).map(s => s.nombre).join(", ");
        const horario = `<button type="button" class="btn btn-sm btn-dark" data-admin-action="abrir-horario" data-id="${p.id}">Horario</button>`;
        return _fila(p.nombre, hace || "Sin servicios asignados", p.activo, "editar-prestador", p.id, horario);
    }).join("") || '<div class="small text-muted">Sin personas en el equipo.</div>';
}

const marcados = () => [...document.querySelectorAll("#pre-servicios input:checked")].map(c => Number(c.value));

function pintarCasillas(seleccion) {
    $("pre-servicios").innerHTML = _catalogo.servicios.map(s =>
        `<label class="form-check"><input type="checkbox" class="form-check-input" value="${s.id}"${seleccion.includes(s.id) ? " checked" : ""}> ${esc(s.nombre)}</label>`
    ).join("") || '<div class="small text-muted">Primero agrega un servicio.</div>';
}

// ───────── Servicios ─────────
function limpiarServicio() {
    _srvId = null;
    $("form-servicio").reset();
    $("btn-servicio").textContent = "Agregar servicio";
}

function editarServicio(id) {
    const s = _catalogo.servicios.find(x => x.id === id);
    _srvId = id;
    $("srv-nombre").value = s.nombre;
    $("srv-precio").value = s.precio;
    $("srv-duracion").value = s.duracion_min;
    $("srv-activo").checked = s.activo;
    $("btn-servicio").textContent = "Guardar cambios";
    $("srv-nombre").focus();
}

async function guardarServicio(evento) {
    evento.preventDefault();
    const sesion = tokenAdmin;
    const ventana = dialogosAdmin.at(-1);
    const negocio = _catNegocio.id;
    const editado = _srvId;
    const datos = {
        nombre: $("srv-nombre").value,
        precio: Number($("srv-precio").value),
        duracion_min: Number($("srv-duracion").value),
        activo: $("srv-activo").checked,
    };
    $("btn-servicio").disabled = true;
    try {
        const r = _srvId
            ? await api(`${_rutaCat()}/servicios/${_srvId}`, "PUT", datos)
            : await api(`${_rutaCat()}/servicios`, "POST", datos);
        if (tokenAdmin !== sesion) return;
        mostrarToast(r.mensaje);
        if (negocio !== _catNegocio.id || !dialogosAdmin.includes(ventana)) return;
        if (_srvId === editado) limpiarServicio();
        await cargarCatalogo();
    } catch (e) {
        if (tokenAdmin === sesion) mostrarToast(e.message, true);
    } finally {
        $("btn-servicio").disabled = false;
    }
}

// ───────── Prestadores ─────────
function mostrarConflictosAdmin(cantidad) {
    const aviso = $("cat-conflictos");
    aviso.classList.toggle("oculto", !cantidad);
    aviso.textContent = cantidad
        ? `${cantidad} ${cantidad === 1 ? "cita en conflicto sigue activa" : "citas en conflicto siguen activas"}. Avisa al dueño para que revise su agenda.`
        : "";
    if (cantidad) aviso.scrollIntoView({ block: "nearest" });
}

function limpiarPrestador() {
    _preId = null;
    $("form-prestador").reset();
    pintarCasillas([]);
    $("btn-prestador").textContent = "Agregar persona";
}

function editarPrestador(id) {
    const p = _catalogo.prestadores.find(x => x.id === id);
    _preId = id;
    $("pre-nombre").value = p.nombre;
    $("pre-activo").checked = p.activo;
    pintarCasillas(p.servicio_ids);
    $("btn-prestador").textContent = "Guardar cambios";
    $("pre-nombre").focus();
}

async function guardarPrestador(evento) {
    evento.preventDefault();
    const sesion = tokenAdmin;
    const ventana = dialogosAdmin.at(-1);
    const negocio = _catNegocio.id;
    const editado = _preId;
    const datos = { nombre: $("pre-nombre").value, activo: $("pre-activo").checked, servicio_ids: marcados() };
    $("btn-prestador").disabled = true;
    try {
        const r = _preId
            ? await api(`${_rutaCat()}/prestadores/${_preId}`, "PUT", datos)
            : await api(`${_rutaCat()}/prestadores`, "POST", datos);
        if (tokenAdmin !== sesion) return;
        mostrarToast(r.mensaje);
        if (negocio !== _catNegocio.id || !dialogosAdmin.includes(ventana)) return;
        mostrarConflictosAdmin(r.cantidad_conflictos);
        if (_preId === editado) limpiarPrestador();
        await cargarCatalogo();
    } catch (e) {
        if (tokenAdmin === sesion) mostrarToast(e.message, true);
    } finally {
        $("btn-prestador").disabled = false;
    }
}