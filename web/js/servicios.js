// Pantalla de servicios: lista, alta, edición y activar/desactivar.
let _servicios = [];

async function cargarServicios() {
    const lista = document.getElementById("servicios-lista");
    lista.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        _servicios = await api("/panel/servicios");
        lista.innerHTML = _htmlServicios();
    } catch (e) {
        lista.innerHTML = htmlEstadoError(e.message, "cargarServicios()");
    }
}

function _htmlServicios() {
    if (!_servicios.length) return '<div class="vacio">Aún no tienes servicios. Agrega el primero con el botón de arriba.</div>';
    return _servicios.map(s => `
        <div class="tarjeta ${s.activo ? "" : "inactiva"}">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-titulo">${esc(s.nombre)}</div>
                    <div class="tarjeta-detalle">${dinero(s.precio)} · ${s.duracion_min} min</div>
                </div>
                ${s.activo ? "" : '<span class="chip">Inactivo</span>'}
            </div>
            <div class="acciones">
                <button class="btn btn-outline-dark btn-sm" onclick="abrirFormServicio(${s.id})">Editar</button>
                <button class="btn btn-outline-secondary btn-sm" onclick="alternarServicio(${s.id})">${s.activo ? "Desactivar" : "Activar"}</button>
            </div>
        </div>`).join("");
}

const DURACIONES = [[30, "30 min"], [45, "45 min"], [60, "1 h"], [90, "1½ h"], [120, "2 h"]];
let _otraDuracion = false;

function _pintarDuraciones() {
    const actual = Number(document.getElementById("srv-duracion").value);
    document.getElementById("srv-duraciones").innerHTML = DURACIONES.concat([["otra", "Otra"]]).map(([min, texto]) => {
        const activo = min === "otra" ? _otraDuracion : !_otraDuracion && min === actual;
        return `<button type="button" class="ficha ${activo ? "activo" : ""}" aria-pressed="${activo}" onclick="elegirDuracion('${min}')">${texto}</button>`;
    }).join("");
    document.getElementById("srv-caja-otra").classList.toggle("oculto", !_otraDuracion);
}

function elegirDuracion(min) {
    _otraDuracion = min === "otra";
    if (!_otraDuracion) document.getElementById("srv-duracion").value = min;
    _pintarDuraciones();
}

// Sin id: servicio nuevo. Con id: edita ese servicio.
function abrirFormServicio(id = null) {
    const s = id ? _servicios.find(x => x.id === id) : null;
    document.getElementById("srv-titulo").textContent = s ? "Editar servicio" : "Nuevo servicio";
    document.getElementById("srv-id").value = s ? s.id : "";
    document.getElementById("srv-nombre").value = s ? s.nombre : "";
    document.getElementById("srv-precio").value = s ? s.precio : "";
    document.getElementById("srv-duracion").value = s ? s.duracion_min : 30;
    document.getElementById("srv-activo").checked = s ? s.activo : true;
    _otraDuracion = !DURACIONES.some(([min]) => min === Number(document.getElementById("srv-duracion").value));
    _pintarDuraciones();
    document.getElementById("srv-msg").textContent = "";
    document.getElementById("btn-guardar-servicio").disabled = false;
    abrirModal("modal-servicio");
}

async function guardarServicio() {
    const id = document.getElementById("srv-id").value;
    const nombre = document.getElementById("srv-nombre").value.trim();
    const precio = parseFloat(document.getElementById("srv-precio").value);
    const duracion = parseInt(document.getElementById("srv-duracion").value, 10);
    const activo = document.getElementById("srv-activo").checked;
    const msg = document.getElementById("srv-msg");
    const boton = document.getElementById("btn-guardar-servicio");

    if (!nombre) { msg.textContent = "Escribe el nombre del servicio."; return; }
    if (isNaN(precio) || precio < 0) { msg.textContent = "Escribe un precio válido (puede ser 0)."; return; }
    if (isNaN(duracion) || duracion < 5 || duracion > 480 || duracion % 5 !== 0) {
        msg.textContent = "La duración debe ser de 5 a 480 minutos, de 5 en 5.";
        return;
    }

    boton.disabled = true;
    try {
        const datos = { nombre, precio, duracion_min: duracion, activo };
        if (id) await api(`/panel/servicios/${id}`, "PUT", datos);
        else await api("/panel/servicios", "POST", datos);
        cerrarModal("modal-servicio");
        mostrarToast(id ? "Servicio actualizado" : "Servicio creado");
        cargarServicios();
    } catch (e) {
        msg.textContent = e.message;
        boton.disabled = false;
    }
}

// Los servicios no se borran (las citas viejas los usan): se desactivan y dejan de verse en la página pública.
async function alternarServicio(id) {
    const s = _servicios.find(x => x.id === id);
    if (!s) return;
    try {
        await api(`/panel/servicios/${id}`, "PUT",
            { nombre: s.nombre, precio: s.precio, duracion_min: s.duracion_min, activo: !s.activo });
        mostrarToast(s.activo ? "Servicio desactivado" : "Servicio activado");
    } catch (e) {
        mostrarToast(e.message, true);
    }
    cargarServicios();
}