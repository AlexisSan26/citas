// Superadmin: lista de negocios, alta, activar/desactivar, vencimiento y seguridad.
function enlaceClientes(slug) {
    const direccion = encodeURIComponent(slug.trim().toLowerCase());
    return window.location.hostname !== "agenda.sancodex.com"
        ? `${window.location.origin}/cita.html?n=${direccion}`
        : `https://citas.sancodex.com/${direccion}`;
}

// Llave distinta a la del panel: entrar aquí no cierra la sesión de dueño en el mismo navegador.
const TOKEN_KEY = "citas_admin_token";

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

function actualizarFondoAdmin() {
    const superior = dialogosAdmin.at(-1)?.modal;
    document.querySelectorAll("#barra, #contenido, #pantalla-login, .modal-fondo").forEach(el => {
        el.inert = !!superior && el !== superior;
    });
}

function abrirModal(id) {
    const modal = $(id);
    if (modal.classList.contains("abierto")) return;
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
}

async function api(ruta, metodo = "GET", cuerpo = null) {
    const sesionInicial = localStorage.getItem(TOKEN_KEY);
    const opciones = { redirect: "error", method: metodo, headers: {} };
    const token = localStorage.getItem(TOKEN_KEY);
    if (token && ruta !== "/login") opciones.headers["Authorization"] = `Bearer ${token}`;
    if (cuerpo !== null) {
        opciones.headers["Content-Type"] = "application/json";
        opciones.body = JSON.stringify(cuerpo);
    }
    let res;
    try {
        res = await fetch(`${API_URL}${ruta}`, opciones);
    } catch (e) {
        throw new Error("Sin conexión con el servidor");
    }
    const datos = await res.json().catch(() => ({}));
    if (res.status === 401 && ruta !== "/login") {
        if (token === localStorage.getItem(TOKEN_KEY)) cerrarSesion(false);
        throw new Error("Sesión expirada");
    }
    if (res.status === 409 && datos.detail?.codigo === "CONFIRMAR_RETIRO" && metodo === "PUT") {
        return confirmarRetiro(ruta, cuerpo, datos.detail, sesionInicial);
    }
    if (!res.ok) {
        if (res.status === 429) throw new Error(`Demasiados intentos. Vuelve a intentarlo en ${Number(res.headers?.get("Retry-After")) || 60} s.`);
        const detalle = Array.isArray(datos.detail)
            ? datos.detail.map(d => d.msg.replace(/^Value error, /, "")).join(". ")
            : datos.detail;
        throw new Error(detalle || "Algo salió mal");
    }
    return datos;
}

// ───────── Sesión ─────────
function cerrarSesion(revocar = true) {
    const token = localStorage.getItem(TOKEN_KEY);
    if (token && revocar) revocarSesion(token, fetch);
    localStorage.removeItem(TOKEN_KEY);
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
        localStorage.setItem(TOKEN_KEY, datos.access_token);
        await cargarNegocios();
    } catch (e) {
        msg.textContent = e.message;
    } finally {
        $("login-codigo").value = "";
        $("btn-login").disabled = false;
    }
}

// ───────── Lista ─────────
async function cargarNegocios() {
    try {
        _negocios = await api("/admin/negocios");
    } catch (e) {
        mostrarToast(e.message, true);
        return;
    }
    $("pantalla-login").classList.add("oculto");
    const previo = document.activeElement.dataset;
    pintarNegocios();
    if (previo.adminAction && previo.id) {
        document.querySelector(`#lista [data-admin-action="${previo.adminAction}"][data-id="${previo.id}"]`)?.focus();
    }
}

function pintarNegocios() {
    if (!_negocios.length) {
        $("lista").innerHTML = '<div class="vacio">Todavía no hay negocios.</div>';
        return;
    }
    $("lista").innerHTML = _negocios.map(n => {
        const estado = !n.activo ? '<span class="chip chip-cancelada">Desactivado</span>'
            : n.vencido ? '<span class="chip chip-no_llego">Vencido</span>'
                : `<span class="chip chip-activa">${n.plan === "prueba" ? "Prueba" : "Activo"}</span>`;
        const vence = n.vence_el ? `Vence el ${n.vence_el.split("-").reverse().join("/")}` : "Sin vencimiento";
        return `<div class="tarjeta">
            <div class="tarjeta-fila">
                <div class="tarjeta-titulo">${esc(n.nombre)}</div>${estado}
            </div>
            <div class="tarjeta-detalle"><a href="${esc(enlaceClientes(n.slug))}" target="_blank" rel="noopener">/${esc(n.slug)}</a> · ${esc(n.email || "sin dueño")}</div>
            <div class="tarjeta-detalle">${vence}</div>
            <div class="acciones">
                <button class="btn btn-sm btn-dark" data-admin-action="abrir-catalogo" data-id="${n.id}">Servicios y prestadores</button>
                <button class="btn btn-sm btn-outline-dark" data-admin-action="abrir-vence" data-id="${n.id}">Vencimiento</button>
                ${n.invitacion_pendiente
                    ? `<button class="btn btn-sm btn-outline-dark" data-admin-action="renovar-invitacion" data-id="${n.id}">Renovar invitación</button>`
                    : ""}
                <button class="btn btn-sm ${n.activo ? "btn-outline-danger" : "btn-success"}" data-admin-action="cambiar-activo" data-id="${n.id}">${n.activo ? "Desactivar" : "Activar"}</button>
            </div>
        </div>`;
    }).join("");
}

const _buscar = id => _negocios.find(n => n.id === id);

async function cambiarActivo(id) {
    const n = _buscar(id);
    if (n.activo && !confirm(`¿Desactivar ${n.nombre}? Su página y su panel dejarán de funcionar.`)) return;
    try {
        const r = await api(`/admin/negocios/${id}/activo`, "PUT", { activo: !n.activo });
        mostrarToast(r.mensaje);
        await cargarNegocios();
    } catch (e) { mostrarToast(e.message, true); }
}

// ───────── Alta ─────────
function abrirAlta() {
    document.querySelector("#modal-alta form").reset();
    $("alta-msg").textContent = "";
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
    $("alta-msg").textContent = "";
    $("btn-alta").disabled = true;
    const datos = {
        nombre: $("alta-nombre").value,
        slug: $("alta-slug").value,
        tipo: $("alta-tipo").value,
        whatsapp: $("alta-whatsapp").value || null,
        email: $("alta-email").value,
        vence_el: $("alta-vence").value || null,
    };
    try {
        const r = await api("/admin/negocios", "POST", datos);
        cerrarModal("modal-alta");
        mostrarInvitacion(datos, r.invitacion);
        await cargarNegocios();
    } catch (e) {
        $("alta-msg").textContent = e.message;
    } finally {
        $("btn-alta").disabled = false;
    }
}

function mostrarInvitacion(negocio, invitacion) {
    const local = window.location.hostname !== "agenda.sancodex.com";
    const origen = local ? window.location.origin : "https://agenda.sancodex.com";
    const panel = local ? "panel.html" : encodeURIComponent(negocio.slug.trim().toLowerCase());
    $("listo-texto").value = `${negocio.nombre.trim()}\nCorreo de acceso: ${negocio.email.trim().toLowerCase()}\n\n`
        + `Activa tu cuenta en 24 horas (un solo uso):\n${origen}/cuenta/activar.html#invitacion=${invitacion}\n\n`
        + `Tu panel: ${origen}/${panel}\nPágina para tus clientes: ${enlaceClientes(negocio.slug)}`;
    abrirModal("modal-listo");
}

async function renovarInvitacion(id) {
    if (!confirm("La invitación anterior dejará de funcionar. ¿Crear otra?")) return;
    try {
        const r = await api(`/admin/negocios/${id}/invitacion`, "POST");
        mostrarInvitacion(_buscar(id), r.invitacion);
    } catch (e) {
        mostrarToast(e.message, true);
    }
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

// ───────── Vencimiento ─────────
function abrirVence(id) {
    _actual = _buscar(id);
    document.querySelector("#modal-vence .vence-nombre").textContent = _actual.nombre;
    $("vence-fecha").value = _actual.vence_el || "";
    abrirModal("modal-vence");
}

// Cuenta desde la fecha actual de vencimiento; si ya pasó o no hay, desde hoy.
function sumarUnMes() {
    const hoy = new Date().toLocaleDateString("en-CA", { timeZone: "America/Mexico_City" });
    const base = $("vence-fecha").value > hoy ? $("vence-fecha").value : hoy;
    const [a, m, d] = base.split("-").map(Number);
    const ultimoDia = new Date(Date.UTC(a, m + 1, 0)).getUTCDate();   // 31 ene + 1 mes = 28 feb
    $("vence-fecha").value = new Date(Date.UTC(a, m, Math.min(d, ultimoDia))).toISOString().slice(0, 10);
}

async function guardarVence() {
    try {
        const r = await api(`/admin/negocios/${_actual.id}/vence`, "PUT", { vence_el: $("vence-fecha").value || null });
        cerrarModal("modal-vence");
        mostrarToast(r.mensaje);
        await cargarNegocios();
    } catch (e) { mostrarToast(e.message, true); }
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
            if (edicion !== edicionFactor) return;
            cerrarSesion(false);
            $("login-msg").textContent = datos.mensaje;
        }
    } catch (e) {
        if (edicion === edicionFactor) $("factor-msg").textContent = e.message;
    } finally {
        if (edicion === edicionFactor) boton.disabled = false;
    }
}

// ───────── Arranque ─────────
if (localStorage.getItem(TOKEN_KEY)) cargarNegocios();