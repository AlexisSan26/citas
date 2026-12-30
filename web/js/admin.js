// Superadmin: lista de negocios, alta, activar/desactivar, vencimiento y seguridad.
function enlaceClientes(slug) {
    const direccion = encodeURIComponent(slug.trim().toLowerCase());
    return window.location.hostname !== "agenda.sancodex.com"
        ? `${window.location.origin}/cita.html?n=${direccion}`
        : `https://citas.sancodex.com/${direccion}`;
}

// Solo durante la vida del documento, sin compartir con el panel.
let tokenAdmin = null;
try { localStorage.removeItem("citas_admin_token"); } catch {}

let _negocios = [];
let _actual = null;        // negocio de la ventana abierta
let _slugEditado = false;

const $ = id => document.getElementById(id);

function esc(texto) {
    return String(texto ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

let _timerToast = null;
function mostrarToast(mensaje, esError = false) {
    const el = $("toast");
    el.textContent = mensaje;
    el.className = "visible" + (esError ? " error" : "");
    clearTimeout(_timerToast);
    _timerToast = setTimeout(() => { el.className = ""; }, 3000);
}

// El editor de horario se abre encima del catálogo.
const dialogosAdmin = [];
const invitacionesPendientes = [];

function actualizarFondoAdmin() {
    const superior = dialogosAdmin.at(-1)?.modal;
    document.querySelectorAll("#barra, #contenido, #pantalla-login, .modal-fondo").forEach(el => {
        el.inert = !!superior && el !== superior;
    });
}

function abrirModal(id) {
    const modal = $(id);
    if (modal.classList.contains("abierto")) return;
    // Una invitación puede llegar después de abrir otro editor.
    if (id === "modal-listo") document.body.append(modal);
    dialogosAdmin.push({ modal, origen: document.activeElement });
    modal.classList.add("abierto");
    actualizarFondoAdmin();
    $(id + "-titulo").focus();
}

function cerrarModal(id) {
    const modal = $(id);
    modal.classList.remove("abierto");
    modal.querySelectorAll('input[type="password"]').forEach(campo => campo.value = "");
    if (id === "modal-factor") limpiarFactor();
    if (id === "modal-listo") $("listo-texto").value = "";
    const indice = dialogosAdmin.findIndex(d => d.modal === modal);
    if (indice < 0) return;
    const [{ origen }] = dialogosAdmin.splice(indice, 1);
    actualizarFondoAdmin();
    if (indice === dialogosAdmin.length) {
        if (origen.isConnected) origen.focus();
        else dialogosAdmin.at(-1)?.modal.querySelector("h5").focus();
    }
    if (id === "modal-listo" && invitacionesPendientes.length) mostrarInvitacion(...invitacionesPendientes.shift());
}

async function api(ruta, metodo = "GET", cuerpo = null) {
    const retiro = metodo === "PUT" && /\/(servicios|prestadores)\//.test(ruta) ? contextoRetiro(ruta) : null;
    const sesionInicial = tokenAdmin;
    const opciones = { redirect: "error", method: metodo, headers: {} };
    const token = tokenAdmin;
    if (token && ruta !== "/login") opciones.headers["Authorization"] = `Bearer ${token}`;
    if (cuerpo !== null) {
        opciones.headers["Content-Type"] = "application/json";
        opciones.body = JSON.stringify(cuerpo);
    }
    const { res, datos } = await peticionJSON(ruta, opciones, fetch, ruta === "/login" ? cuerpo.email : "");
    if (res.status === 401 && ruta !== "/login") {
        if (token === tokenAdmin) cerrarSesion(false);
        throw new Error(datos.detail || "Sesión expirada");
    }
    if (res.status === 409 && datos.detail?.codigo === "CONFIRMAR_RETIRO" && metodo === "PUT") {
        return await confirmarRetiro(ruta, cuerpo, datos.detail, sesionInicial, retiro);
    }
    if (!res.ok) {
        const detalle = Array.isArray(datos.detail)
            ? datos.detail.map(d => d.msg.replace(/^Value error, /, "")).join(". ")
            : datos.detail;
        throw new Error(detalle || "Algo salió mal");
    }
    return datos;
}

// ───────── Sesión ─────────
function cerrarSesion(revocar = true) {
    if (typeof cerrarDialogoActual === "function") cerrarDialogoActual();
    const token = tokenAdmin;
    if (token && revocar) revocarSesion(token, fetch);
    tokenAdmin = null;
    invitacionesPendientes.length = 0;
    ++lecturaLista;
    paginaActual = 1;
    _actual = null;
    $("revision-datos").hidden = true;
    $("revision-datos").textContent = "";
    $("filtros").reset();
    $("resultados").textContent = $("pagina").textContent = $("recibos").textContent = "";
    _negocios = [];
    $("lista").innerHTML = "";
    document.querySelectorAll(".modal-fondo").forEach(m => cerrarModal(m.id));
    $("listo-texto").value = "";
    $("login-pass").value = "";
    $("login-codigo").value = "";
    $("pantalla-login").classList.remove("oculto");
}

async function iniciarSesion(evento) {
    evento.preventDefault();
    const msg = $("login-msg");
    msg.textContent = "";
    $("btn-login").disabled = true;
    try {
        const datos = await api("/login", "POST", { email: $("login-email").value.trim(), password: $("login-pass").value,
            codigo: $("login-codigo").value.trim() });
        if (datos.rol !== "admin") { msg.textContent = "Esta sección es solo para el administrador."; return; }
        $("login-pass").value = "";
        tokenAdmin = datos.access_token;
        await cargarNegocios();
    } catch (e) {
        msg.textContent = e.message;
    } finally {
        $("login-codigo").value = "";
        $("btn-login").disabled = false;
    }
}

// ───────── Lista ─────────
let paginaActual = 1;
let lecturaLista = 0;
let hayLugares = false;

async function cargarNegocios(pagina = paginaActual) {
    const lectura = ++lecturaLista;
    const params = new URLSearchParams({ pagina, estado: $("filtro-estado").value });
    if ($("buscar-negocio").value.trim()) params.set("buscar", $("buscar-negocio").value.trim());
    if ($("filtro-hasta").value) params.set("hasta", $("filtro-hasta").value);
    try {
        const r = await api("/admin/negocios?" + params);
        if (lectura !== lecturaLista) return;
        _negocios = r.negocios;
        $("revision-datos").hidden = !r.revisiones;
        $("revision-datos").textContent = r.revisiones ?
            `Negocios pendientes de revisión de datos · ${r.revisiones}. Filtra por «Revisar conservación». Nada se borra automáticamente.` : "";
        paginaActual = r.pagina;
        hayLugares = r.fundador_disponible;
        $("pagina").textContent = `${r.pagina} de ${r.paginas} · ${r.total} negocios`;
        $("anterior").disabled = r.pagina === 1;
        $("siguiente").disabled = r.pagina === r.paginas;
        $("resultados").innerHTML = `Clics · Probar ${r.clics.probar || 0} · Demo ${r.clics.demo || 0}` +
            r.giros.map(g => `<p class="my-1"><b>${esc(g.tipo)}</b> · ${g.altas} altas · ${g.publicados} publicados ·
                ${g.con_reserva} con reserva pública · ${g.con_pago} con pago</p>`).join("");
    } catch (e) {
        if (lectura === lecturaLista) mostrarToast(e.message, true);
        return;
    }
    $("pantalla-login").classList.add("oculto");
    const previo = document.activeElement.dataset;
    pintarNegocios();
    if (previo.adminAction && previo.id) {
        document.querySelector(`#lista [data-admin-action="${previo.adminAction}"][data-id="${previo.id}"]`)?.focus();
    }
}

const nombrePlan = nivel => ({ solo: "Solo", equipo: "Equipo", barberia: "Negocio" })[nivel] || "—";

function pintarNegocios() {
    if (!_negocios.length) {
        $("lista").innerHTML = '<div class="vacio">Sin negocios para estos filtros.</div>';
        return;
    }
    $("lista").innerHTML = _negocios.map(n => {
        const estado = !n.activo ? '<span class="chip chip-cancelada">Desactivado</span>'
            : n.vencido ? '<span class="chip chip-no_llego">Vencido</span>'
                : `<span class="chip chip-activa">${({ prueba: "Prueba", invitacion: "Invitación pendiente", cortesia: "Cortesía", pagado: "Cobrado" })[n.plan] || "Activo"}</span>`;
        const vence = n.vence_el ? `Vence el ${n.vence_el.split("-").reverse().join("/")}` : "Sin vencimiento";
        return `<div class="tarjeta">
            <div class="tarjeta-fila flex-wrap text-break">
                <div class="tarjeta-titulo">${esc(n.nombre)}</div>${estado}
            </div>
            <div class="tarjeta-detalle text-break">${n.publicado ? `<a href="${esc(enlaceClientes(n.slug))}" target="_blank" rel="noopener">/${esc(n.slug)}</a>` : `Borrador · /${esc(n.slug)}`} · ${esc(n.email || "sin dueño")}</div>
            <div class="tarjeta-detalle">${vence} · ${nombrePlan(n.nivel)} · Equipo ${n.profesionales}/${n.cupo}</div>
            ${n.revisar_cuenta ? '<p class="small fw-bold">Revisar cuenta · 90 días desde el vencimiento.</p>' : ""}
            ${n.revisar_historial ? '<p class="small fw-bold">Revisar historial · citas de 24 meses o más.</p>' : ""}
            <details class="small my-2">
                <summary>${n.citas} citas · Última creada ${n.ultima_cita_creada || "—"}</summary>
                ID del negocio ${n.id} · Alta ${n.alta} · Publicación ${n.publicado_el || (n.publicado ? "anterior, sin fecha" : "pendiente")}<br>
                Primera reserva pública ${n.primera_reserva_publica || "—"} · Primer pago ${n.primer_pago || "—"}
            </details>
            <div class="acciones">
                <button class="btn btn-sm btn-dark" data-admin-action="abrir-catalogo" data-id="${n.id}">Servicios y prestadores</button>
                <button class="btn btn-sm btn-outline-dark" data-admin-action="abrir-vence" data-id="${n.id}">Suscripción</button>
                ${n.invitacion_pendiente
                    ? `<button class="btn btn-sm btn-outline-dark" data-admin-action="renovar-invitacion" data-id="${n.id}">Renovar invitación</button>`
                    : ""}
                <button class="btn btn-sm ${n.activo ? "btn-outline-danger" : "btn-success"}" data-admin-action="cambiar-activo" data-id="${n.id}">${n.activo ? "Desactivar" : "Activar"}</button>
            </div>
        </div>`;
    }).join("");
}

const _buscar = id => _negocios.find(n => n.id === id);

async function cambiarActivo(id, boton) {
    const sesion = tokenAdmin;
    const n = _buscar(id);
    if (!n) return;
    const vigente = contextoDialogo(() => [lecturaLista, _buscar(id)]);
    if (n.activo && (!await pedirDecision({ origen: boton, titulo: `¿Desactivar ${n.nombre}?`, accion: "Desactivar", peligro: true,
        mensaje: "Su página y su panel dejarán de funcionar.", vigente }) || !vigente())) return;
    return guardarUnaVez(boton, async () => {
        try {
            const r = await api(`/admin/negocios/${id}/activo`, "PUT", { activo: !n.activo });
            if (tokenAdmin !== sesion) return;
            mostrarToast(n.nombre + " · " + r.mensaje);
            await cargarNegocios();
        } catch (e) { if (tokenAdmin === sesion) mostrarToast(n.nombre + " · " + e.message, true); }
    });
}

// ───────── Alta ─────────
function abrirAlta() {
    document.querySelector("#modal-alta form").reset();
    $("alta-msg").textContent = "";
    llenarZonas($("alta-zona"));
    _slugEditado = false;
    verSlug();
    abrirModal("modal-alta");
}

// "Barbería El Filo" -> "barberia-el-filo" (mientras no se escriba la dirección a mano)
function sugerirSlug() {
    if (_slugEditado) return;
    $("alta-slug").value = $("alta-nombre").value.normalize("NFD").replace(/[\u0300-\u036f]/g, "")
        .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
    verSlug();
}

function verSlug() {
    $("alta-slug-vista").textContent = `citas.sancodex.com/${$("alta-slug").value.trim().toLowerCase()}`;
}

async function guardarAlta(evento) {
    evento.preventDefault();
    const sesion = tokenAdmin;
    const ventana = dialogosAdmin.at(-1);
    $("alta-msg").textContent = "";
    $("btn-alta").disabled = true;
    const datos = {
        nombre: $("alta-nombre").value,
        slug: $("alta-slug").value,
        tipo: $("alta-tipo").value,
        zona_horaria: $("alta-zona").value,
        whatsapp: $("alta-whatsapp").value || null,
        repetir_whatsapp: $("alta-repetir-whatsapp").value || null,
        email: $("alta-email").value,
    };
    try {
        const r = await api("/admin/negocios", "POST", datos);
        if (tokenAdmin !== sesion) return;
        if (dialogosAdmin.includes(ventana)) cerrarModal("modal-alta");
        mostrarInvitacion(datos, r.invitacion);
        await cargarNegocios();
    } catch (e) {
        if (tokenAdmin !== sesion) return;
        if (dialogosAdmin.includes(ventana)) $("alta-msg").textContent = e.message;
        else mostrarToast(e.message, true);
    } finally {
        $("btn-alta").disabled = false;
    }
}

function mostrarInvitacion(negocio, invitacion) {
    if (dialogosAdmin.some(d => d.modal.id === "modal-listo")) {
        invitacionesPendientes.push([negocio, invitacion]);
        return;
    }
    const local = window.location.hostname !== "agenda.sancodex.com";
    const origen = local ? window.location.origin : "https://agenda.sancodex.com";
    const panel = local ? "panel.html" : encodeURIComponent(negocio.slug.trim().toLowerCase());
    $("listo-texto").value = `${negocio.nombre.trim()}\nCorreo de acceso: ${negocio.email.trim().toLowerCase()}\n\n`
        + `Activa tu cuenta en 24 horas (un solo uso):\n${origen}/cuenta/activar.html#invitacion=${invitacion}\n\n`
        + `Tu panel: ${origen}/${panel}\nPágina para tus clientes después de revisar y publicar: ${enlaceClientes(negocio.slug)}`;
    abrirModal("modal-listo");
}

async function renovarInvitacion(id, boton) {
    const sesion = tokenAdmin;
    const negocio = _buscar(id);
    if (!negocio?.invitacion_pendiente) return;
    const vigente = contextoDialogo(() => [lecturaLista, _buscar(id)]);
    if (!await pedirDecision({ origen: boton, titulo: `Renovar invitación de ${negocio.nombre}`, accion: "Crear invitación",
        mensaje: "La invitación anterior dejará de funcionar.", vigente }) || !vigente()) return;
    return guardarUnaVez(boton, async () => {
        try {
            const r = await api(`/admin/negocios/${id}/invitacion`, "POST");
            if (tokenAdmin === sesion) mostrarInvitacion(negocio, r.invitacion);
        } catch (e) {
            if (tokenAdmin === sesion) mostrarToast(e.message, true);
        }
    });
}

async function copiarDatos() {
    try {
        await navigator.clipboard.writeText($("listo-texto").value);
        mostrarToast("Copiado");
    } catch (e) {
        $("listo-texto").select();
        mostrarToast("Mantén presionado el texto para copiarlo", true);
    }
}

function cerrarListo() {
    $("listo-texto").value = "";   // no conservar la invitación al cerrar
    cerrarModal("modal-listo");
}

// ───────── Suscripciones ─────────
function abrirVence(id) {
    _actual = _buscar(id);
    document.querySelector("#modal-vence .vence-nombre").textContent = _actual.nombre;
    $("vence-fecha").value = _actual.vence_el || "";
    $("cobro-nivel").value = _actual.renovar || _actual.nivel || "barberia";
    $("cobro-fundador").parentElement.hidden = !!_actual.primer_pago || !hayLugares;
    $("info-fundador").textContent = _actual.lugar
        ? `Fundador #${_actual.lugar} · ${_actual.fin_fundador ? "Fin del descuento " + _actual.fin_fundador : "Descuento perdido"}`
        : (!hayLugares ? "Los diez lugares de fundador ya se asignaron." : "");
    $("cobro-fundador").checked = false;
    $("cobro-meses").value = "1";
    $("cobro-metodo").value = $("cobro-aceptacion").value = $("cobro-ref").value = $("cobro-importe").value = $("cobro-msg").textContent = "";
    abrirModal("modal-vence");
    cargarRecibos(id);
}

async function cargarRecibos(id) {
    const lista = $("recibos");
    lista.textContent = "Consultando…";
    try {
        const filas = await api(`/admin/negocios/${id}/cobros`);
        if (_actual?.id !== id) return;
        lista.innerHTML = filas.map(r => `<p class="mt-2">#${r.recibo} · ${esc(r.referencia)} · $${esc(r.importe)} MXN
            <br>${nombrePlan(r.nivel)} · ${r.desde} a ${r.hasta}<br>Pago ${r.fecha_pago} · Operador ${r.operador_id}
            <br>${esc(r.metodo || "Método sin registrar")} · Oferta ${esc(r.oferta_version || "anterior")} · Folio ${esc(r.folio_aceptacion || "—")}
            <br>Recibo interno. No es CFDI.</p>`).join("") || "Sin cobros.";
    } catch (e) {
        if (_actual?.id === id) lista.textContent = e.message;
    }
}

async function registrarCobro(boton) {
    const negocio = _actual;
    const sesion = tokenAdmin;
    const ventana = dialogosAdmin.at(-1);
    const mismoEditor = () => dialogosAdmin.includes(ventana) && _actual?.id === negocio.id;
    const vigente = contextoDialogo(() => [_actual, valoresEditor($("modal-vence"))]);
    const ruta = `/admin/negocios/${negocio.id}`;
    const msg = $("cobro-msg");
    const datos = { fundador: $("cobro-fundador").checked, nivel: $("cobro-nivel").value, meses: Number($("cobro-meses").value) };
    const referencia = $("cobro-ref").value.trim();
    const importe = Number($("cobro-importe").value);
    const metodo = $("cobro-metodo").value;
    const folio_aceptacion = $("cobro-aceptacion").value.trim();
    if (!metodo || !/^[A-Za-z0-9_-]{1,64}$/.test(folio_aceptacion)) {
        msg.textContent = "Elige el método e indica el folio con letras, números o guiones.";
        return;
    }
    boton.disabled = true;
    msg.textContent = "";
    try {
        const periodo = await api(ruta + "/cotizar-cobro", "POST", datos);
        if (!vigente() || _actual !== negocio || !$("modal-vence").classList.contains("abierto")) return;
        if (!referencia || importe !== periodo.importe) {
            msg.textContent = `Comprueba la referencia y el total de $${periodo.importe} MXN para ${datos.meses} mes(es).`;
            return;
        }
        if (!await pedirDecision({ titulo: "Revisar cobro", accion: "Registrar cobro", vigente, origen: boton,
            mensaje: `¿Verificaste el pago de ${negocio.nombre} y su aceptación de la oferta ${periodo.oferta_version}?\n${metodo} · Folio ${folio_aceptacion}\n${referencia} · $${importe} MXN · ${nombrePlan(datos.nivel)}\nDel ${periodo.desde} al ${periodo.hasta} · Cupo desde ${periodo.aplica_el}` }) || !vigente()) return;
        const r = await api(ruta + "/cobros", "POST", { ...datos, ...periodo, referencia, metodo, folio_aceptacion, confirmado: true });
        if (tokenAdmin !== sesion) return;
        const recibo = `Recibo #${r.recibo} · $${r.importe} MXN · vence el ${r.hasta}. No es CFDI.`;
        if (mismoEditor()) {
            msg.textContent = recibo;
            $("cobro-fundador").checked = false;
            $("cobro-fundador").parentElement.hidden = true;
            $("vence-fecha").value = r.hasta;
            $("cobro-metodo").value = $("cobro-aceptacion").value = $("cobro-ref").value = $("cobro-importe").value = "";
            cargarRecibos(negocio.id);
        } else mostrarToast(negocio.nombre + " · " + recibo);
        await cargarNegocios();
    } catch (e) {
        if (tokenAdmin !== sesion) return;
        const error = e.message + " Revisa los recibos antes de volver a registrar.";
        if (mismoEditor()) {
            msg.textContent = error;
            cargarRecibos(negocio.id);
        } else mostrarToast(negocio.nombre + " · " + error, true);
    } finally { boton.disabled = false; }
}

async function guardarVence(boton = document.querySelector('[data-admin-click="guardar-vencimiento"]')) {
    const negocio = _actual;
    const sesion = tokenAdmin;
    const ventana = dialogosAdmin.at(-1);
    const mismoEditor = () => dialogosAdmin.includes(ventana) && _actual?.id === negocio.id;
    const vence_el = $("vence-fecha").value;
    if (!vence_el) { $("cobro-msg").textContent = "Elige el último día de cortesía."; return; }
    const vigente = contextoDialogo(() => [_actual, $("vence-fecha").value]);
    if (!await pedirDecision({ origen: boton, titulo: "Dar cortesía", accion: "Dar cortesía", vigente,
        mensaje: `${negocio.nombre} tendrá acceso hasta ${vence_el} sin registrar un pago.` }) || !vigente()) return;
    return guardarUnaVez(boton, async () => {
        try {
            const r = await api(`/admin/negocios/${negocio.id}/vence`, "PUT", { vence_el });
            if (tokenAdmin !== sesion) return;
            if (mismoEditor()) cerrarModal("modal-vence");
            mostrarToast(negocio.nombre + " · " + r.mensaje);
            await cargarNegocios();
        } catch (e) {
            if (tokenAdmin !== sesion) return;
            if (mismoEditor()) $("cobro-msg").textContent = e.message;
            else mostrarToast(negocio.nombre + " · " + e.message, true);
        }
    });
}

let altaFactor = null;
let edicionFactor = 0;

function limpiarFactor() {
    edicionFactor++;
    altaFactor = null;
    $("factor-inicio").hidden = $("factor-password").disabled = false;
    $("factor-alta").hidden = $("factor-alta").disabled = true;
    $("factor-guardados").checked = false;
    $("factor-secreto").textContent = $("factor-copias").value = $("factor-msg").textContent = "";
    $("factor-boton").textContent = "Preparar";
    $("factor-boton").disabled = false;
}

async function guardarFactor(evento) {
    evento.preventDefault();
    const boton = $("factor-boton");
    if (boton.disabled) return;
    boton.disabled = true;
    const edicion = edicionFactor;
    const sesion = tokenAdmin;
    $("factor-msg").textContent = "";
    try {
        if (!altaFactor) {
            const datos = await api("/admin/factor/preparar", "POST", { password: $("factor-password").value });
            if (edicion !== edicionFactor) return;
            altaFactor = datos.alta;
            $("factor-password").value = "";
            $("factor-inicio").hidden = $("factor-password").disabled = true;
            $("factor-secreto").textContent = datos.secreto;
            $("factor-copias").value = datos.respaldos.join("\n");
            $("factor-alta").hidden = $("factor-alta").disabled = false;
            boton.textContent = "Activar segundo factor";
        } else {
            const datos = await api("/admin/factor/confirmar", "POST", {
                alta: altaFactor, codigo: $("factor-codigo").value, guardados: $("factor-guardados").checked
            });
            // La confirmación revoca la sesión incluso si ya se cerró el editor.
            if (tokenAdmin !== sesion) return;
            cerrarSesion(false);
            $("login-msg").textContent = datos.mensaje;
        }
    } catch (e) {
        if (tokenAdmin !== sesion) return;
        if (edicion === edicionFactor) $("factor-msg").textContent = e.message;
        else mostrarToast(e.message, true);
    } finally {
        if (edicion === edicionFactor) boton.disabled = false;
    }
}
