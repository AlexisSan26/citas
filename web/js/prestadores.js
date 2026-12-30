// Pantalla de prestadores: lista, alta, edición, servicios que hace cada uno y activar/desactivar.
let _prestadores = [];
let _prestadorOriginal = null;
let _serviciosDePrestadores = [];   // todos los servicios del negocio (para las casillas del formulario)

async function _traerServiciosParaPrestadores() {
    _serviciosDePrestadores = await leerCachePanel("/panel/servicios");
}

function cargarPrestadores(cambio) {
    const pintar = (prestadores, servicios) => {
        [_prestadores, _serviciosDePrestadores] = [prestadores, servicios];
        pintarTarjetasCatalogo(document.getElementById("prestadores-lista"), _htmlPrestadores());
    };
    const confirmado = cambio?.id && [conRegistroGuardado(_prestadores, cambio), _serviciosDePrestadores];
    return cargarListaCatalogo("prestadores", ["/panel/prestadores", "/panel/servicios"], pintar, confirmado);
}

function _nombresServicios(ids) {
    const nombres = ids.map(id => _serviciosDePrestadores.find(s => s.id === id))
        .filter(Boolean).map(s => esc(s.nombre));
    return nombres.length ? nombres.join(", ") : "Sin servicios asignados";
}

function _htmlPrestadores() {
    if (!_prestadores.length) return '<div class="vacio">Aún no hay nadie en tu equipo. Agrega a la primera persona con el botón de arriba.</div>';
    return _prestadores.map(p => `
        <div data-catalogo-id="${p.id}" class="tarjeta ${p.activo ? "" : "inactiva"}">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-titulo">${esc(p.nombre)}</div>
                    <div class="tarjeta-detalle">${_nombresServicios(p.servicio_ids)}</div>
                </div>
                ${p.activo ? "" : '<span class="chip">Inactivo</span>'}
            </div>
            <div class="acciones">
                <button class="btn btn-dark btn-sm" data-panel-action="prestador-ir-horario" data-id="${p.id}"><i class="bi bi-clock" aria-hidden="true"></i> Horario</button>
                <button class="btn btn-outline-dark btn-sm" data-panel-action="prestador-editar" data-id="${p.id}">Editar</button>
                <button class="btn btn-outline-secondary btn-sm" data-panel-action="prestador-alternar" data-id="${p.id}">${p.activo ? "Desactivar" : "Activar"}</button>
            </div>
        </div>`).join("");
}

function irAHorario(id) {   // abre Horarios ya con esa persona elegida
    _horPreseleccion = String(id);
    irA("horarios");
}

// Sin id: prestador nuevo. Con id: edita ese prestador.
async function abrirFormPrestador(id = null) {
    const sesion = sesionCachePanel;
    try {
        await _traerServiciosParaPrestadores();   // por si se creó un servicio hace un momento
    } catch (e) {
        mostrarToast(e.message, true);
        return;
    }
    if (!cachePanelVigente(sesion)) return;
    const p = id ? _prestadores.find(x => x.id === id) : null;
    _prestadorOriginal = p ? { ...p } : null;
    document.getElementById("prest-titulo").textContent = p ? "Editar persona" : "Nueva persona";
    document.getElementById("prest-id").value = p ? p.id : "";
    document.getElementById("prest-nombre").value = p ? p.nombre : "";
    document.getElementById("prest-activo").checked = p ? p.activo : true;
    document.getElementById("prest-msg").textContent = "";
    document.getElementById("btn-guardar-prestador").disabled = false;

    const asignados = p ? p.servicio_ids : [];
    document.getElementById("prest-servicios").innerHTML = _serviciosDePrestadores.length
        ? _serviciosDePrestadores.map(s => `
            <div class="form-check">
                <input class="form-check-input" type="checkbox" id="prest-srv-${s.id}" value="${s.id}"
                       ${asignados.includes(s.id) ? "checked" : ""}>
                <label class="form-check-label" for="prest-srv-${s.id}">${esc(s.nombre)}${s.activo ? "" : " (inactivo)"}</label>
            </div>`).join("")
        : '<div class="text-muted small">Primero crea tus servicios en la pantalla Servicios.</div>';
    abrirModal("modal-prestador");
}

async function guardarPrestador() {
    const id = document.getElementById("prest-id").value;
    const nombre = document.getElementById("prest-nombre").value.trim();
    const activo = document.getElementById("prest-activo").checked;
    const servicio_ids = [...document.querySelectorAll("#prest-servicios input:checked")]
        .map(i => parseInt(i.value, 10)).sort((a, b) => a - b);
    const msg = document.getElementById("prest-msg");
    const boton = document.getElementById("btn-guardar-prestador");

    if (!nombre) { msg.textContent = "Escribe el nombre."; return; }

    if (boton.disabled) return;
    boton.disabled = true;
    const sesion = sesionCachePanel;
    const original = _prestadorOriginal;
    const ventana = _ventanasPanel.at(-1);
    const mismaEdicion = () => sesionCachePanel === sesion && original === _prestadorOriginal && _ventanasPanel.includes(ventana);
    try {
        const datos = { nombre, activo, servicio_ids };
        let r, cambio;
        if (id) {
            const actualizados = await datosEdicionPanel("/panel/prestadores", original, datos, sesion);
            if (!mismaEdicion() || !document.getElementById("modal-prestador").classList.contains("abierto")) return;
            r = await escribirPanel(`/panel/prestadores/${id}`, "PUT", actualizados);
            cambio = { ...original, ...actualizados };
        } else {
            r = await escribirPanel("/panel/prestadores", "POST", datos);
            cambio = { ...datos, id: r.id, tiene_horario: false };
        }
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) cerrarModal("modal-prestador");
        mostrarToast(id ? "Datos actualizados" : "Listo. Ahora ponle su horario con el botón «Horario»");
        cargarPrestadores(cambio);
        mostrarAfectadas(r.citas_en_conflicto, AVISO_DESACTIVADO);
    } catch (e) {
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) msg.textContent = e.message;
        else mostrarToast(e.message, true);
        if (id) cargarPrestadores();
    } finally {
        if (mismaEdicion()) boton.disabled = false;
    }
}

const AVISO_DESACTIVADO = "Siguen agendadas. Toca «Ver» para cancelarlas y avisar al cliente; para moverlas, primero vuelve a activar a la persona.";

// Los prestadores no se borran (sus citas viejas se conservan): se desactivan y dejan de recibir citas.
async function alternarPrestador(id, boton) {
    const mostrado = _prestadores.find(x => x.id === id);
    if (!mostrado) return;
    if (mostrado.activo) {
        const vigente = contextoDialogo(() => _prestadores.find(x => x.id === id));
        if (!await pedirDecision({ origen: boton, titulo: `¿Desactivar a ${mostrado.nombre}?`, accion: "Desactivar", peligro: true,
            mensaje: "Dejará de aparecer para agendar citas nuevas.", vigente }) || !vigente()) return;
    }
    const sesion = sesionCachePanel;
    const activo = !mostrado.activo;
    return guardarUnaVez(boton, async () => {
        let cambio;
        try {
            const actual = await registroActualPanel("/panel/prestadores", id, sesion);
            if (actual.activo !== activo) {
                const { nombre, servicio_ids } = actual;
                const r = await escribirPanel(`/panel/prestadores/${id}`, "PUT", { nombre, activo, servicio_ids });
                mostrarAfectadas(r.citas_en_conflicto, AVISO_DESACTIVADO);
            }
            cambio = { ...actual, activo };
            mostrarToast(activo ? `${actual.nombre} vuelve a recibir citas` : `${actual.nombre} ya no recibe citas`);
        } catch (e) {
            if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
        }
        if (cachePanelVigente(sesion)) await cargarPrestadores(cambio);
    });
}
