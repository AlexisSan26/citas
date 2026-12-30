// Pantalla de servicios: lista, alta, edición y activar/desactivar.
let _servicios = [];
let _extras = [];
let _servicioOriginal = null;
let _varianteOriginal = null;
let _extraOriginal = null;

// Servicios y Mi equipo mantienen la última lista de esta sesión durante el refresco.
function conRegistroGuardado(registros, cambio) {
    const resto = registros.filter(r => r.id !== cambio.id);
    // Conservar el orden de la API también mientras llega la lectura de verificación.
    return [...resto, cambio].sort((a, b) => {
        const prioridad = cambio.servicio_id
            ? a.servicio_id - b.servicio_id || (a.orden ?? 0) - (b.orden ?? 0)
            : Number(b.activo) - Number(a.activo);
        return prioridad || a.nombre.localeCompare(b.nombre, "es", { sensitivity: "base" });
    });
}

function pintarTarjetasCatalogo(lista, html) {
    const plantilla = document.createElement("template");
    plantilla.innerHTML = html;
    const foco = document.activeElement;
    const anteriores = new Map([...lista.children].map(el => [el.dataset.catalogoId, el]));
    const animar = lista.querySelector("[data-catalogo-id]") && lista.offsetHeight && !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const posiciones = new Map();
    if (animar) for (const el of anteriores.values()) posiciones.set(el, el.getBoundingClientRect().top);
    let posicion = lista.firstElementChild;
    for (const nueva of [...plantilla.content.children]) {
        const id = nueva.dataset.catalogoId;
        const anterior = anteriores.get(id);
        const tarjeta = anterior?.isEqualNode(nueva) ? anterior : nueva;
        if (tarjeta !== posicion) lista.insertBefore(tarjeta, posicion);
        if (anterior && anterior !== tarjeta) anterior.remove();
        posicion = tarjeta.nextElementSibling;
        anteriores.delete(id);
    }
    for (const el of anteriores.values()) el.remove();
    if (foco && lista.contains(foco) && document.activeElement !== foco) foco.focus({ preventScroll: true });
    if (foco && !foco.isConnected && foco.dataset.panelAction) {
        const { panelAction, id } = foco.dataset;
        const controles = lista.querySelectorAll("[data-panel-action][data-id]");
        const reemplazo = [...controles].find(el => el.dataset.panelAction === panelAction && el.dataset.id === id);
        reemplazo?.focus({ preventScroll: true });
    }
    if (animar) for (const el of lista.children) {
        const rect = el.getBoundingClientRect();
        if (!el.animate || rect.bottom < 0 || rect.top > innerHeight) continue;
        const nueva = !posiciones.has(el);
        const salto = nueva ? 6 : Math.round(posiciones.get(el) - rect.top);
        if (!salto) continue;
        const opacidad = Number(getComputedStyle(el).opacity);
        el.animate([{ transform: `translateY(${Math.max(-96, Math.min(96, salto))}px)`, opacity: nueva ? opacidad * .65 : opacidad },
                    { transform: "none", opacity: opacidad }], { duration: 190, easing: "ease-out" });
    }
}

async function cargarListaCatalogo(nombre, rutas, pintar, confirmado) {
    const lista = document.getElementById(nombre + "-lista");
    const sesion = sesionCachePanel;
    const solicitud = lista.solicitud = (lista.solicitud || 0) + 1;
    const vigente = () => cachePanelVigente(sesion) && lista.solicitud === solicitud;
    if (confirmado) pintar(...confirmado);
    else if (!pintarCachePanel(rutas, pintar) && !lista.firstElementChild) {
        lista.innerHTML = '<div class="vacio">Cargando…</div>';
    }
    try {
        const datos = await leerVariosCachePanel(rutas);
        if (vigente()) pintar(...datos);
    } catch (e) {
        if (!vigente()) return;
        if (lista.querySelector("[data-catalogo-id]")) {
            lista.querySelector(".vacio")?.remove();
            lista.insertAdjacentHTML("beforeend", htmlEstadoError("No se pudo actualizar la lista. " + e.message, nombre));
        } else lista.innerHTML = htmlEstadoError(e.message, nombre);
    }
}

function cargarServicios(cambio) {
    const pintar = (servicios, extras) => {
        [_servicios, _extras] = [servicios, extras];
        pintarTarjetasCatalogo(document.getElementById("servicios-lista"), _htmlServicios());
    };
    const confirmado = cambio?.id && (cambio.servicio_id
        ? [_servicios, conRegistroGuardado(_extras, cambio)]
        : [conRegistroGuardado(_servicios, cambio), _extras]);
    return cargarListaCatalogo("servicios", ["/panel/servicios", "/panel/servicios/extras"], pintar, confirmado);
}

function _htmlServicios() {
    const principales = _servicios.filter(s => !s.padre_id);
    if (!principales.length) return '<div class="vacio">Aún no tienes servicios. Agrega el primero con el botón de arriba.</div>';
    return principales.map(s => {
        const variantes = _servicios.filter(v => v.padre_id === s.id);
        const extras = _extras.filter(e => e.servicio_id === s.id);
        const activas = variantes.filter(v => v.activo);
        const precio = activas.length
            ? `Desde ${dinero(Math.min(...activas.map(v => v.precio)))}`
            : dinero(s.precio);
        const detalle = variantes.length
            ? variantes.map(v => `
                <div class="tarjeta-fila">
                    <div><strong>${esc(v.nombre)}</strong><div class="tarjeta-detalle">${dinero(v.precio)} · ${v.duracion_min} min ${v.activo ? "" : "· Inactiva"}</div></div>
                    <button class="btn btn-outline-secondary btn-sm" data-panel-action="servicio-editar-variante" data-servicio-id="${s.id}" data-id="${v.id}">Editar</button>
                </div>`).join("")
            : `<div class="tarjeta-detalle">${s.duracion_min} min</div>`;
        const listaExtras = extras.map(e => `
            <div class="tarjeta-fila">
                <div><strong>${esc(e.nombre)}</strong><div class="tarjeta-detalle">+${dinero(e.precio)} · +${e.duracion_min} min ${e.activo ? "" : "· Inactivo"}</div></div>
                <button class="btn btn-outline-secondary btn-sm" data-panel-action="servicio-editar-extra" data-servicio-id="${s.id}" data-id="${e.id}">Editar</button>
            </div>`).join("");
        return `
        <div data-catalogo-id="${s.id}" class="tarjeta ${s.activo ? "" : "inactiva"}">
            <div class="tarjeta-fila">
                <div><div class="tarjeta-titulo">${esc(s.nombre)}</div><div class="tarjeta-detalle">${precio} ${s.activo ? "" : "· Inactivo"}</div></div>
                <button class="btn btn-outline-dark btn-sm" data-panel-action="servicio-editar" data-id="${s.id}">Editar</button>
            </div>
            ${variantes.length && !activas.length ? `<div class="tarjeta-detalle">${s.duracion_min} min</div>` : ""}
            ${variantes.length ? `<div class="mt-2"><strong class="small">Variantes</strong>${detalle}</div>` : detalle}
            ${extras.length ? `<div class="mt-2"><strong class="small">Extras</strong>${listaExtras}</div>` : ""}
            <div class="acciones mt-2">
                <button class="btn btn-outline-dark btn-sm" data-panel-action="servicio-nueva-variante" data-id="${s.id}">+ Variante</button>
                <button class="btn btn-outline-dark btn-sm" data-panel-action="servicio-nuevo-extra" data-id="${s.id}">+ Extra</button>
                <button class="btn btn-outline-secondary btn-sm" data-panel-action="servicio-alternar" data-id="${s.id}">${s.activo ? "Desactivar" : "Activar"}</button>
            </div>
        </div>`;
    }).join("");
}


function _limpiarErrorPrecio(campo) {
    campo.removeAttribute("aria-invalid");
    document.getElementById(campo.id + "-error").textContent = "";
}

function _precioExplicito(campo) {
    if (campo.value.trim() && campo.validity.valid) return true;
    campo.setAttribute("aria-invalid", "true");
    document.getElementById(campo.id + "-error").textContent =
        "Escribe un precio válido. Si es gratis, escribe 0.";
    campo.focus();
    return false;
}

function abrirFormVariante(servicioId, varianteId = null) {
    const v = varianteId ? _servicios.find(x => x.id === varianteId) : null;
    _varianteOriginal = v ? { ...v } : null;
    document.getElementById("var-servicio-id").value = servicioId;
    document.getElementById("var-id").value = v ? v.id : "";
    document.getElementById("var-nombre").value = v ? v.nombre : "";
    document.getElementById("var-precio").value = v ? v.precio : "";
    document.getElementById("var-duracion").value = v ? v.duracion_min : 30;
    document.getElementById("var-activo").checked = v ? v.activo : true;
    document.getElementById("var-msg").textContent = "";
    _limpiarErrorPrecio(document.getElementById("var-precio"));
    document.getElementById("var-titulo").textContent = v ? "Editar variante" : "Nueva variante";
    document.getElementById("btn-guardar-variante").disabled = false;
    abrirModal("modal-variante");
}

async function guardarVariante() {
    const precio = document.getElementById("var-precio");
    if (!_precioExplicito(precio)) return;
    const servicioId = document.getElementById("var-servicio-id").value;
    const id = document.getElementById("var-id").value;
    const datos = {
        nombre: document.getElementById("var-nombre").value.trim(),
        precio: Number(precio.value),
        duracion_min: Number(document.getElementById("var-duracion").value),
        activo: document.getElementById("var-activo").checked,
    };
    const msg = document.getElementById("var-msg");
    const boton = document.getElementById("btn-guardar-variante");
    if (!datos.nombre || !Number.isFinite(datos.precio) || datos.precio < 0 ||
        !Number.isInteger(datos.duracion_min) || datos.duracion_min < 5 ||
        datos.duracion_min > 480 || datos.duracion_min % 5) {
        msg.textContent = "Revisa el nombre, precio y duración (de 5 a 480 minutos, de 5 en 5).";
        return;
    }
    if (boton.disabled) return;
    boton.disabled = true;
    const sesion = sesionCachePanel;
    const original = _varianteOriginal;
    const ventana = _ventanasPanel.at(-1);
    const mismaEdicion = () => sesionCachePanel === sesion && original === _varianteOriginal && _ventanasPanel.includes(ventana);
    try {
        let cambio;
        if (id) {
            const actualizados = await datosEdicionPanel("/panel/servicios", original, datos, sesion);
            if (!mismaEdicion() || !document.getElementById("modal-variante").classList.contains("abierto")) return;
            await escribirPanel(`/panel/servicios/variantes/${id}`, "PUT", actualizados);
            cambio = { ...original, ...actualizados };
        } else {
            const r = await escribirPanel(`/panel/servicios/${servicioId}/variantes`, "POST", datos);
            cambio = { ...datos, id: r.id, padre_id: Number(servicioId) };
        }
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) cerrarModal("modal-variante");
        mostrarToast(id ? "Variante actualizada" : "Variante creada");
        cargarServicios(cambio);
    } catch (e) {
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) msg.textContent = e.message;
        else mostrarToast(e.message, true);
        if (id) cargarServicios();
    } finally {
        if (mismaEdicion()) boton.disabled = false;
    }
}

function abrirFormExtra(servicioId, extraId = null) {
    const e = extraId ? _extras.find(x => x.id === extraId) : null;
    _extraOriginal = e ? { ...e } : null;
    document.getElementById("ext-servicio-id").value = servicioId;
    document.getElementById("ext-id").value = e ? e.id : "";
    document.getElementById("ext-nombre").value = e ? e.nombre : "";
    document.getElementById("ext-precio").value = e ? e.precio : "";
    document.getElementById("ext-duracion").value = e ? e.duracion_min : 0;
    document.getElementById("ext-activo").checked = e ? e.activo : true;
    document.getElementById("ext-msg").textContent = "";
    _limpiarErrorPrecio(document.getElementById("ext-precio"));
    document.getElementById("ext-titulo").textContent = e ? "Editar extra" : "Nuevo extra";
    document.getElementById("btn-guardar-extra").disabled = false;
    abrirModal("modal-extra");
}

async function guardarExtra() {
    const precio = document.getElementById("ext-precio");
    if (!_precioExplicito(precio)) return;
    const servicioId = document.getElementById("ext-servicio-id").value;
    const id = document.getElementById("ext-id").value;
    const datos = {
        nombre: document.getElementById("ext-nombre").value.trim(),
        precio: Number(precio.value),
        duracion_min: Number(document.getElementById("ext-duracion").value),
        activo: document.getElementById("ext-activo").checked,
    };
    const msg = document.getElementById("ext-msg");
    const boton = document.getElementById("btn-guardar-extra");
    if (!datos.nombre || !Number.isFinite(datos.precio) || datos.precio < 0 ||
        !Number.isInteger(datos.duracion_min) || datos.duracion_min < 0 ||
        datos.duracion_min > 480 || datos.duracion_min % 5) {
        msg.textContent = "Revisa el nombre, precio y duración (de 0 a 480 minutos, de 5 en 5).";
        return;
    }
    if (boton.disabled) return;
    boton.disabled = true;
    const sesion = sesionCachePanel;
    const original = _extraOriginal;
    const ventana = _ventanasPanel.at(-1);
    const mismaEdicion = () => sesionCachePanel === sesion && original === _extraOriginal && _ventanasPanel.includes(ventana);
    try {
        let cambio;
        if (id) {
            const actualizados = await datosEdicionPanel("/panel/servicios/extras", original, datos, sesion);
            if (!mismaEdicion() || !document.getElementById("modal-extra").classList.contains("abierto")) return;
            await escribirPanel(`/panel/servicios/extras/${id}`, "PUT", actualizados);
            cambio = { ...original, ...actualizados };
        } else {
            const r = await escribirPanel(`/panel/servicios/${servicioId}/extras`, "POST", datos);
            cambio = { ...datos, id: r.id, servicio_id: Number(servicioId) };
        }
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) cerrarModal("modal-extra");
        mostrarToast(id ? "Extra actualizado" : "Extra creado");
        cargarServicios(cambio);
    } catch (e) {
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) msg.textContent = e.message;
        else mostrarToast(e.message, true);
        if (id) cargarServicios();
    } finally {
        if (mismaEdicion()) boton.disabled = false;
    }
}

const DURACIONES = [[30, "30 min"], [45, "45 min"], [60, "1 h"], [90, "1½ h"], [120, "2 h"]];
let _otraDuracion = false;

function _pintarDuraciones() {
    const actual = Number(document.getElementById("srv-duracion").value);
    document.getElementById("srv-duraciones").innerHTML = DURACIONES.concat([["otra", "Otra"]]).map(([min, texto]) => {
        const activo = min === "otra" ? _otraDuracion : !_otraDuracion && min === actual;
        return `<button type="button" class="ficha ${activo ? "activo" : ""}" aria-pressed="${activo}" data-panel-action="servicio-elegir-duracion" data-duracion="${min}">${texto}</button>`;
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
    _servicioOriginal = s ? { ...s } : null;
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

    if (boton.disabled) return;
    boton.disabled = true;
    const sesion = sesionCachePanel;
    const original = _servicioOriginal;
    const ventana = _ventanasPanel.at(-1);
    const mismaEdicion = () => sesionCachePanel === sesion && original === _servicioOriginal && _ventanasPanel.includes(ventana);
    try {
        const datos = { nombre, precio, duracion_min: duracion, activo };
        let cambio;
        if (id) {
            const actualizados = await datosEdicionPanel("/panel/servicios", original, datos, sesion);
            if (!mismaEdicion() || !document.getElementById("modal-servicio").classList.contains("abierto")) return;
            await escribirPanel(`/panel/servicios/${id}`, "PUT", actualizados);
            cambio = { ...original, ...actualizados };
        } else {
            const r = await escribirPanel("/panel/servicios", "POST", datos);
            cambio = { ...datos, id: r.id, padre_id: null };
        }
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) cerrarModal("modal-servicio");
        mostrarToast(id ? "Servicio actualizado" : "Servicio creado");
        cargarServicios(cambio);
    } catch (e) {
        if (!cachePanelVigente(sesion)) return;
        if (mismaEdicion()) msg.textContent = e.message;
        else mostrarToast(e.message, true);
        if (id) cargarServicios();
    } finally {
        if (mismaEdicion()) boton.disabled = false;
    }
}

// Los servicios no se borran (las citas viejas los usan): se desactivan y dejan de verse en la página pública.
async function alternarServicio(id, boton) {
    const mostrado = _servicios.find(x => x.id === id);
    if (!mostrado) return;
    const sesion = sesionCachePanel;
    const activo = !mostrado.activo;
    return guardarUnaVez(boton, async () => {
        let cambio;
        try {
            const actual = await registroActualPanel("/panel/servicios", id, sesion);
            if (actual.activo !== activo) {
                const { nombre, precio, duracion_min } = actual;
                await escribirPanel(`/panel/servicios/${id}`, "PUT", { nombre, precio, duracion_min, activo });
            }
            cambio = { ...actual, activo };
            mostrarToast(activo ? "Servicio activado" : "Servicio desactivado");
        } catch (e) {
            if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
        }
        if (cachePanelVigente(sesion)) await cargarServicios(cambio);
    });
}
