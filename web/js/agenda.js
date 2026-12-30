// Pantalla de agenda: citas de un día, con acciones para el dueño.
let _agendaReq = 0;  // descarta respuestas viejas si el dueño cambia de día rápido
let _contenidoAgenda = "";
let _ultimaLectura = null;
let _fallosAgenda = 0;
let _refrescoAgenda = 0;
let _citasAgenda = [];  // las usa agendar.js para mover una cita

const ETIQUETA_ESTADO = { activa: "Activa", cancelada: "Cancelada", no_llego: "No llegó", completada: "Completada" };

const monedaAgenda = new Intl.NumberFormat("es-MX", {
    style: "currency", currency: "MXN", minimumFractionDigits: 0, maximumFractionDigits: 2,
});

function dinero(n) {  // también la usa servicios.js
    return monedaAgenda.format(Number(n));
}

function _fechaAgenda() {
    return document.getElementById("agenda-fecha").value || hoyMX();
}

function abrirAgenda() {
    const campo = document.getElementById("agenda-fecha");
    const sesion = sesionCachePanel;
    if (!sesion.fechaManual || !campo.value) campo.value = hoyMX();
    if (sesion.planVencido) document.getElementById("agenda-prestador").value = "";
    alternarCalendarioAgenda(false, false);
    limpiarHorasAgenda();
    const citas = cargarAgenda({ actualizarHoras: false });
    // El filtro y la disponibilidad se cargan en paralelo sin retener las citas.
    if (!sesion.planVencido) cargarFiltrosAgenda(sesion);
    return citas;
}

async function cargarFiltrosAgenda(sesion) {
    const rutas = ["/panel/prestadores", "/panel/servicios"];
    const filtro = document.getElementById("agenda-prestador");
    let pintado;
    const pintar = (prestadores, servicios) => {
        pintado = [prestadores, servicios];
        const elegido = filtro.value;
        filtro.innerHTML = '<option value="">Todo el equipo</option>' + prestadores.map(p =>
            `<option value="${p.id}">${esc(p.nombre)}${p.activo ? "" : " (inactivo)"}</option>`).join("");
        if (prestadores.some(p => String(p.id) === elegido)) filtro.value = elegido;
        if (filtro.value !== elegido) cargarAgenda({ actualizarHoras: false });
        configurarDisponibilidadAgenda(servicios, prestadores);
    };
    pintarCachePanel(rutas, pintar);
    const catalogo = leerVariosCachePanel(rutas);
    cargarOnboarding();
    try {
        const [prestadores, servicios] = await catalogo;
        if (!cachePanelVigente(sesion) || document.body.dataset.pantalla !== "agenda") return;
        if (!pintado || JSON.stringify(pintado) !== JSON.stringify([prestadores, servicios])) pintar(prestadores, servicios);
    } catch (e) {
        if (!pintado && cachePanelVigente(sesion)) document.getElementById("agenda-horas-estado").textContent = e.message;
    }
}

function cargarOnboarding() {
    const panel = document.getElementById("onboarding-panel");
    panel.hidden = !sesionCachePanel.borrador;
    if (panel.hidden || panel.querySelector("input")) return;
    const pasos = [
        ["precios", "Servicios, precios y duración", "servicios"],
        ["equipo", "Equipo y asignaciones", "prestadores"],
        ["horarios", "Horarios de atención", "horarios"],
        ["contacto", "WhatsApp del negocio", "apariencia"],
        ["zona_horaria", "Zona horaria · " + ZONAS_MX[sesionCachePanel.zona], "apariencia"],
    ];
    document.getElementById("onboarding-lista").innerHTML = pasos.map(([clave, texto, destino]) =>
        `<div class="onboarding-tarea">
            <label class="onboarding-contenido"><span><input class="form-check-input" type="checkbox" name="${clave}"> ${texto}</span></label>
            <button class="btn btn-sm btn-outline-dark" data-panel-action="onboarding-ir" data-destino="${destino}">Revisar</button>
        </div>`).join("");
}

async function publicarAgenda(boton) {
    const sesion = sesionCachePanel;
    const mensaje = document.getElementById("publicar-msg");
    const campos = [...document.querySelectorAll("#onboarding-lista input")];
    const falta = campos.find(c => !c.checked);
    if (falta) {
        mensaje.textContent = "Confirma los cuatro puntos y la zona horaria para publicar.";
        falta.focus();
        return;
    }
    boton.disabled = true;
    try {
        await api("/panel/publicar", "PUT", Object.fromEntries(campos.map(c => [c.name, c.name === "zona_horaria" ? sesion.zona : c.checked])));
        if (!cachePanelVigente(sesion)) return;
        sesion.borrador = false;
        pintarFichaPanel(fichaPanel());
        cargarOnboarding();
        irA("enlace");
        mostrarToast("Página publicada. Ya puedes compartirla.");
    } catch (e) {
        if (cachePanelVigente(sesion)) mensaje.textContent = e.message;
    } finally {
        boton.disabled = false;
    }
}

// Tira de días del formulario de reserva.
function htmlTiraDias(desde, cuantos, elegido) {
    const hoy = hoyMX();
    return Array.from({ length: cuantos }, (_, i) => {
        const f = sumarDias(desde, i);
        const d = new Date(f + "T12:00:00Z");
        const nombre = f === hoy ? "hoy" : d.toLocaleDateString("es-MX", { weekday: "short", timeZone: "UTC" }).replace(".", "");
        return `<button type="button" class="dia-ficha ${f === elegido ? "activo" : ""}" aria-pressed="${f === elegido}"
                    aria-label="${esc(fechaLarga(f))}" data-accion="elegirDiaCita" data-fecha="${f}"><small>${nombre}</small><b>${d.getUTCDate()}</b></button>`;
    }).join("");
}

function irADiaAgenda(fecha) {
    sesionCachePanel.fechaManual = true;
    document.getElementById("agenda-fecha").value = fecha;
    cargarAgenda();
    if (document.getElementById("agenda-plegar").getClientRects().length) alternarCalendarioAgenda();
    else document.querySelector('#agenda-dias [aria-pressed="true"]')?.focus();
}

// Las tarjetas confirmadas nunca se sobrescriben con una suposición. Cada envío
// pendiente pertenece a una sola sesión y se superpone también a las lecturas automáticas.
function cambiosAgenda() {
    return sesionCachePanel.cambiosAgenda ??= new Map();
}

function pintarCitasAgenda() {
    if (!sesionCachePanel.vistaAgenda) return;
    const lista = document.getElementById("agenda-lista");
    const fecha = _fechaAgenda();
    const cambios = cambiosAgenda();
    const visibles = _citasAgenda.map(c => {
        const cambio = cambios.get(c.id);
        if (!cambio) return c;
        return { ...c, estado: cambio.estado ?? c.estado, pendiente: cambio.verificar ? "Por verificar" : "Guardando…" };
    });
    visibles.picoReservas = _citasAgenda.picoReservas;
    const pendientes = visibles.filter(c => c.pendiente);
    const progreso = document.getElementById("agenda-progreso");
    const mensaje = pendientes.some(c => c.pendiente === "Guardando…")
        ? "Guardando…" : pendientes.length ? "Cambio por verificar" : "";
    if (progreso.textContent !== mensaje) progreso.textContent = mensaje;
    mostrarAvisoProximaCita(fecha, visibles);
    const contenido = _htmlAgenda(fecha, visibles, sesionCachePanel.planVencido);
    if (contenido === _contenidoAgenda && lista.querySelector(".agenda-resumen")) return;
    _contenidoAgenda = contenido;
    repintarAgenda(lista, contenido);
}

function recibirAgenda(sesion, vista, citas) {
    sesion.vistaAgenda = vista;
    _citasAgenda = citas;
    // Solo una lectura posterior a la pérdida de respuesta desbloquea la cita.
    for (const [id, cambio] of cambiosAgenda()) {
        if (cambio.verificar && (cambio.vista === vista || citas.some(c => c.id === id))) {
            cambiosAgenda().delete(id);
        }
    }
    pintarCitasAgenda();
    registrarLecturaAgenda();
}

function avisarAgendaDesactualizada() {
    document.getElementById("agenda-ultima-hora").textContent = horaLecturaAgenda(_ultimaLectura);
    document.getElementById("agenda-desactualizada").hidden = false;
}

async function cargarAgenda({ actualizarHoras = true, sincronizarPersona = false, guardada = null, trasCambio = false } = {}) {
    const lista = document.getElementById("agenda-lista");
    const fecha = _fechaAgenda();
    const prestador = document.getElementById("agenda-prestador").value;
    const sesion = sesionCachePanel;
    const vista = fecha + "/" + prestador;
    const conservar = sesion.vistaAgenda === vista;
    const peticion = ++_agendaReq;
    const corresponde = guardada && guardada.fecha === fecha &&
        (!prestador || String(guardada.prestador_id) === prestador);
    if (!conservar) {
        const titulo = fechaLarga(fecha);
        document.getElementById("agenda-titulo-fecha").textContent = titulo.charAt(0).toUpperCase() + titulo.slice(1);
        pintarCalendarioAgenda(fecha);
        sesion.vistaAgenda = null;
        _citasAgenda = [];
        _contenidoAgenda = "";
        _ultimaLectura = null;
        document.getElementById("agenda-lectura").textContent = "";
        document.getElementById("agenda-progreso").textContent = "";
        _fallosAgenda = 0;
        document.getElementById("agenda-desactualizada").hidden = true;
        mostrarAvisoProximaCita(fecha, []);
        // Si cambia de día, muestra lo confirmado sin inventar los totales del nuevo día.
        lista.innerHTML = corresponde
            ? `<div class="tarjeta" role="status"><strong>${esc(guardada.cliente_nombre)}</strong>
                · ${_hora12Cita(guardada.hora_inicio)}<br>Consultando las demás citas…</div>`
            : '<div class="vacio">Cargando…</div>';
    } else {
        if (guardada) {
            const indice = _citasAgenda.findIndex(c => c.id === guardada.id);
            if (corresponde) {
                if (indice < 0) _citasAgenda.push(guardada);
                else _citasAgenda[indice] = guardada;
            } else if (indice >= 0) _citasAgenda.splice(indice, 1);
        }
        pintarCitasAgenda();
    }
    if (actualizarHoras && !sesion.planVencido) {
        if (sincronizarPersona) elegirServicioLibreAgenda(prestador);
        else cargarHorasLibresAgenda({ silencioso: conservar });
    }
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}` + (prestador ? `&prestador_id=${prestador}` : ""));
        if (peticion !== _agendaReq || !cachePanelVigente(sesion)) return;
        recibirAgenda(sesion, vista, citas);
    } catch (e) {
        if (peticion !== _agendaReq || !cachePanelVigente(sesion)) return;
        if (!conservar) lista.innerHTML = htmlEstadoError(e.message, "agenda");
        else if (trasCambio || ++_fallosAgenda >= 2) avisarAgendaDesactualizada();
    }
}

function proximaCitaPorAvisar(citas, fecha, hoy, horaActual) {
    if (fecha !== hoy) return null;
    const minutos = hora => {
        const [h, m] = hora.split(":").map(Number);
        return h * 60 + m;
    };
    const ahora = minutos(horaActual);
    return citas.filter(c => {
        if (c.estado !== "activa" || c.revisar_zona) return false;
        if (c.inicio_utc) {
            const segundos = c.inicio_utc - Date.now() / 1000;
            return segundos > 0 && segundos <= 900;
        }
        const faltan = minutos(c.hora_inicio) - ahora;
        return faltan > 0 && faltan <= 15;
    }).sort((a, b) => a.hora_inicio.localeCompare(b.hora_inicio))[0] ?? null;
}

function mostrarAvisoProximaCita(fecha, citas) {
    const volumen = document.getElementById("agenda-volumen");
    if (volumen) {
        volumen.hidden = !citas.picoReservas;
        volumen.textContent = citas.picoReservas
            ? `Volumen inusual en las últimas 24 h. Recibiste ${citas.picoReservas} reservas públicas en 10 minutos. Revisa los contactos antes de compartir enlaces. No se canceló ninguna cita.`
            : "";
    }
    const aviso = document.getElementById("agenda-aviso-proxima");
    const hora = new Date().toLocaleTimeString("en-GB", {
        timeZone: zonaPanel(), hour: "2-digit", minute: "2-digit", hour12: false,
    });
    const cita = proximaCitaPorAvisar(citas, fecha, hoyMX(), hora);
    const texto = cita ? `Próxima en 15 minutos o menos: ${cita.cliente_nombre} · ${_hora12Cita(cita.hora_inicio)}` : "";
    aviso.hidden = !cita;
    if (aviso.textContent !== texto) aviso.textContent = texto;
}

function _citaYaEmpezo(c, fecha, ahora, hoy) {
    return fecha < hoy || (fecha === hoy && c.hora_inicio <= ahora);
}

function _citaYaTermino(c, fecha, ahora, hoy) {
    return fecha < hoy || (fecha === hoy && c.hora_fin <= ahora);
}

function _htmlAgenda(fecha, citas, planVencido = false) {
    const hoy = hoyMX();
    const ahora = new Date().toLocaleTimeString("en-GB", { timeZone: zonaPanel(), hour: "2-digit", minute: "2-digit", hour12: false });
    const porHora = [...citas].sort((a, b) => a.hora_inicio.localeCompare(b.hora_inicio));
    const abiertas = porHora.filter(c => c.estado === "activa");
    const proximas = abiertas.filter(c => !_citaYaEmpezo(c, fecha, ahora, hoy));
    const enCurso = abiertas.filter(c => _citaYaEmpezo(c, fecha, ahora, hoy) && !_citaYaTermino(c, fecha, ahora, hoy));
    const pendientes = abiertas.filter(c => _citaYaTermino(c, fecha, ahora, hoy));
    const historial = porHora.filter(c => c.estado !== "activa");
    const siguiente = proximas[0];
    const cabecera = `
        ${siguiente ? `<div class="agenda-siguiente">
            <div class="agenda-siguiente-icono"><i class="bi bi-calendar2-check" aria-hidden="true"></i></div>
            <span><small>Próxima cita</small><strong>${esc(siguiente.cliente_nombre)}</strong>
            <small>${esc(siguiente.servicio)} · ${esc(siguiente.prestador)}</small></span>
            <time>${_hora12Cita(siguiente.hora_inicio)}</time>
        </div>` : ""}
        <div class="agenda-resumen" aria-label="Resumen de citas del día">
            <div class="agenda-metrica"><strong>${proximas.length}</strong><span>Próximas</span></div>
            <div class="agenda-metrica"><strong>${enCurso.length}</strong><span>En curso</span></div>
            <div class="agenda-metrica"><strong>${pendientes.length}</strong><span>Por cerrar</span></div>
        </div>`;
    if (!citas.length) return cabecera + '<div class="vacio">No hay citas para la fecha y el filtro elegidos.</div>';

    const tarjeta = c => {
        const tel = esc(c.cliente_telefono);
        const pendienteCierre = c.estado === "activa" && _citaYaTermino(c, fecha, ahora, hoy);
        const enCurso = c.estado === "activa" && !pendienteCierre && _citaYaEmpezo(c, fecha, ahora, hoy);
        const etiquetaEstado = pendienteCierre ? "Pendiente de cierre" : enCurso ? "En curso"
            : c.estado === "activa" ? "Próxima" : ETIQUETA_ESTADO[c.estado] || c.estado;
        const chip = pendienteCierre ? "pendiente" : enCurso ? "curso" : c.estado;
        const telVisible = tel.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
        // A la vista solo lo de diario; lo que se usa poco (y lo que borra) queda detrás de «Más».
        const acciones = c.pendiente ? `<div class="agenda-operacion" role="status">${c.pendiente}</div>` : planVencido
            ? (c.estado === "activa" ? `<div class="acciones"><button class="btn btn-outline-danger" data-panel-action="agenda-cancelar" data-id="${c.id}">Cancelar cita</button></div>` : "")
            : c.estado !== "activa" ? _htmlCorregirEstado(c) : `
            <div class="acciones">
                ${enCurso || pendienteCierre
                    ? `<button class="btn btn-outline-success btn-sm" data-panel-action="agenda-completar" data-id="${c.id}"><i class="bi bi-check2" aria-hidden="true"></i> Completar</button>`
                    : `<button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-mover-cita" data-id="${c.id}"><i class="bi bi-calendar2-event" aria-hidden="true"></i> Cambiar hora</button>`}
                <button class="btn btn-outline-secondary btn-sm" aria-expanded="false" data-panel-action="agenda-ver-mas"><i class="bi bi-three-dots" aria-hidden="true"></i> Más</button>
            </div>
            <div class="acciones acciones-mas oculto">
                ${!enCurso && !pendienteCierre ? `<button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-renovar-enlace" data-id="${c.id}">Renovar enlace</button>
                    <button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-corregir-telefono" data-id="${c.id}">Corregir WhatsApp</button>` : ""}
                ${tel ? `<a class="btn btn-outline-dark btn-sm" href="https://wa.me/52${tel}" target="_blank" rel="noopener"><i class="bi bi-whatsapp" aria-hidden="true"></i> WhatsApp</a>` : ""}
                ${enCurso || pendienteCierre ? `
                    ${fecha < hoy ? '<small>Cierra esta cita y crea otra para una nueva fecha.</small>' :
                        `<button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-mover-cita" data-id="${c.id}">Cambiar hora</button>`}
                    <button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="no_llego">No llegó</button>` : ""}
                <button class="btn btn-outline-danger btn-sm" data-panel-action="agenda-cancelar" data-id="${c.id}">Cancelar cita</button>
                ${tel ? `<button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-bloquear" data-id="${c.id}"><i class="bi bi-shield-lock" aria-hidden="true"></i> Bloquear número</button>` : ""}
            </div>`;
        return `
        <div data-cita-id="${c.id}" class="tarjeta ${c.estado === "cancelada" ? "inactiva" : ""}">
            <div class="tarjeta-fila">
                <div>
                    ${c.revisar_zona && c.estado === "activa" ? '<strong>Revisa la hora con el cliente por el cambio de horario.</strong>' : ""}
                    <div class="tarjeta-hora">${_hora12Cita(c.hora_inicio)} – ${_hora12Cita(c.hora_fin)}</div>
                    <div class="tarjeta-titulo">${esc(c.cliente_nombre)}</div>
                    <div class="tarjeta-detalle">${esc(c.servicio)} · ${esc(c.prestador)} · ${dinero(c.precio)}</div>
                    ${c.extras && c.extras.length ? `<div class="tarjeta-detalle">Extras: ${c.extras.map(e => esc(e.nombre)).join(", ")}</div>` : ""}
                    ${tel ? `<div class="tarjeta-detalle"><i class="bi bi-telephone" aria-hidden="true"></i> <a href="tel:+52${tel}">${telVisible}</a></div>` : ""}
                </div>
                <span class="chip chip-${esc(chip)}">${esc(etiquetaEstado)}</span>
            </div>${acciones}
        </div>`;
    };
    const grupo = (titulo, filas) => filas.length ? `
        <section class="agenda-grupo" data-grupo="${titulo}">
            <h3>${titulo} <span>${filas.length}</span></h3>
            ${filas.map(tarjeta).join("")}
        </section>` : "";
    return cabecera + grupo("Próximas", proximas) + grupo("En curso", enCurso)
        + grupo("Pendientes de cierre", pendientes)
        + (historial.length ? `<details class="agenda-historial">
            <summary>Historial del día <span>${historial.length}</span></summary>
            ${historial.map(tarjeta).join("")}
        </details>` : "");
}

// Una cita marcada por error se puede corregir entre «no llegó» y «completada» (no vuelve a activa).
function _htmlCorregirEstado(c) {
    if (c.estado === "no_llego") return `<div class="acciones"><button class="btn btn-outline-success btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="completada">Corregir: sí asistió</button></div>`;
    if (c.estado === "completada") return `<div class="acciones"><button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="no_llego">Corregir: no llegó</button></div>`;
    return "";
}

async function descargarAgendaDia() {
    const sesion = sesionCachePanel;
    const fecha = _fechaAgenda();
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}`);
        if (!cachePanelVigente(sesion) || fecha !== _fechaAgenda()) return;
        // Exportar solo la información de atención, sin enlaces privados ni identificadores.
        const filas = citas.map(c => [c.hora_inicio + " – " + c.hora_fin, c.estado, c.cliente_nombre,
            c.cliente_telefono, c.prestador, c.servicio, c.extras.map(e => e.nombre).join(", "), dinero(c.precio)]
            .filter(Boolean).join(" · "));
        const archivo = new Blob([["Agenda " + fecha, ...filas].join("\n")], {type: "text/plain;charset=utf-8"});
        const enlace = document.createElement("a");
        enlace.href = URL.createObjectURL(archivo);
        enlace.download = `agenda-${fecha}.txt`;
        enlace.click();
        setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
    }
}

function moverDiaAgenda(dias) {
    sesionCachePanel.fechaManual = true;
    document.getElementById("agenda-fecha").value = sumarDias(_fechaAgenda(), dias);
    cargarAgenda();
}

function hoyAgenda() {
    sesionCachePanel.fechaManual = false;
    document.getElementById("agenda-fecha").value = hoyMX();
    return cargarAgenda();
}

const MENSAJE_ESTADO = {
    no_llego: "Marcada como «no llegó»",
    completada: "Marcada como completada",
    cancelada: "Cita cancelada",
};

async function cambiarEstadoCita(id, estado) {
    const { mismaSesion, mismaVentana } = capturarContextoModal();
    const cita = _citasAgenda.find(c => c.id === id);
    const cambios = cambiosAgenda();
    if (!cita || cambios.has(id)) return;
    const cliente = cita.cliente_nombre;
    if (estado === "no_llego" && !await confirmarEstado(cita, "Marcar como no llegó", "Marcar inasistencia",
        "Después solo podrás cambiarla a «completada».")) return;
    const vista = sesionCachePanel.vistaAgenda;
    const estabaActiva = cita.estado === "activa";
    cambios.set(id, { estado, vista });
    pintarCitasAgenda();
    try {
        await api(`/panel/citas/${id}/estado`, "PUT", { estado });
    } catch (e) {
        if (!mismaSesion()) return;
        if (e.incierto) cambios.set(id, { verificar: true, vista });
        else cambios.delete(id);
        mostrarToast(`${e.incierto ? "No se confirmó el cambio en" : "Error al actualizar"} la cita de ${cliente}. ${e.message}`, true);
        cargarAgenda({ trasCambio: true });
        return;
    }
    if (!mismaSesion()) return;
    cambios.delete(id);
    const actual = _citasAgenda.find(c => c.id === id);
    if (actual) actual.estado = estado;
    mostrarToast(`${MENSAJE_ESTADO[estado]} · ${cliente}`);
    cargarAgenda({ trasCambio: true, actualizarHoras: estabaActiva });
    if (mismaVentana() && estado === "cancelada" && vista === sesionCachePanel.vistaAgenda && actual
        && document.body.dataset.pantalla === "agenda") ofrecerAvisoCliente("cancelada", cita);
}

function verMasCita(boton) {
    const abierto = !boton.closest(".tarjeta").querySelector(".acciones-mas").classList.toggle("oculto");
    boton.setAttribute("aria-expanded", abierto);
    boton.innerHTML = abierto ? '<i class="bi bi-chevron-up" aria-hidden="true"></i> Menos' : '<i class="bi bi-three-dots" aria-hidden="true"></i> Más';
}

async function renovarEnlaceCita(id, boton, corregir = false) {
    const sesion = sesionCachePanel;
    const cita = _citasAgenda.find(c => c.id === id);
    if (!cita || boton.disabled) return;
    const vigente = contextoCita(id);
    const detalle = datosCitaDialogo(cita);
    let datos = null;
    if (corregir) {
        const numero = await pedirDecision({ titulo: "Corregir WhatsApp", accion: "Revisar cambio",
            mensaje: detalle + "\nVerifica los 10 dígitos con el cliente.", telefono: cita.cliente_telefono || "", vigente, origen: boton });
        if (numero === null || !vigente()) return;
        const telefono = numero.replace(/\D/g, "");
        if (telefono.length !== 10) return mostrarToast("Escribe los 10 dígitos del WhatsApp.", true);
        datos = { telefono, token_actual: cita.token };
    }
    const cambio = datos ? `Cambiar el WhatsApp de ${cita.cliente_nombre} a +52 ${datos.telefono}. ` : "";
    if (!await pedirDecision({ titulo: "Renovar enlace privado", accion: "Generar enlace", vigente, origen: boton,
        mensaje: detalle + "\n" + cambio + "El enlace anterior dejará de funcionar." }) || !vigente()) return;
    boton.disabled = true;
    try {
        const { slug, token } = await api(`/panel/citas/${id}/renovar-enlace`, "POST", datos);
        if (!cachePanelVigente(sesion)) return;
        _citasRecordatorios = [];
        document.getElementById("rec-lista").replaceChildren();
        if (document.body.dataset.pantalla === "recordatorios") abrirRecordatorios();
        const url = new URL(urlDeNegocio(slug));
        url.hash = "t=" + encodeURIComponent(token);
        cargarAgenda({ trasCambio: true, actualizarHoras: false });
        // El enlace anterior ya no sirve. Conserva el nuevo aunque haya otra decisión abierta.
        let abierto;
        while (cachePanelVigente(sesion) && (abierto = document.querySelector("dialog[open]"))) {
            await new Promise(resolve => abierto.addEventListener("close", resolve, { once: true }));
        }
        if (cachePanelVigente(sesion)) {
            await pedirDecision({ titulo: "Enlace renovado", mensaje: detalle + "\nCompártelo solo con el cliente.",
                enlace: url.href, origen: vigente() ? boton : document.activeElement, vigente: () => cachePanelVigente(sesion) });
        }
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
    } finally {
        boton.disabled = false;
    }
}

function contextoCita(id) {
    return contextoDialogo(() => [sesionCachePanel.vistaAgenda, _citasAgenda.find(c => c.id === id), cambiosAgenda().has(id)]);
}

async function confirmarEstado(cita, titulo, accion, aviso = "", peligro = false) {
    const vigente = contextoCita(cita.id);
    const mensaje = [datosCitaDialogo(cita), aviso].filter(Boolean).join("\n");
    return await pedirDecision({ titulo, mensaje, accion, peligro, vigente }) && vigente();
}

async function completarCita(id) {
    const cita = _citasAgenda.find(c => c.id === id);
    if (cita && await confirmarEstado(cita, "Completar cita", "Marcar completada")) return cambiarEstadoCita(id, "completada");
}

async function cancelarCitaPanel(id) {
    const cita = _citasAgenda.find(c => c.id === id);
    if (!cita || !await confirmarEstado(cita, "¿Cancelar esta cita?", "Cancelar cita",
        "La hora quedará libre para otros clientes.", true)) return;
    return cambiarEstadoCita(id, "cancelada");
}

// ───────── La agenda se actualiza sola ─────────
// Intervalo distinto por panel para escalonar las lecturas, al volver a la app y al llegar un aviso. Solo con la agenda a la vista.
const SEGUNDOS_ACTUALIZAR = 45;

function _sePuedeActualizar() {
    return !document.hidden && !sesionCachePanel?.arrancando && !document.querySelector("dialog[open]")
        && document.body.dataset.pantalla === "agenda"
        && document.getElementById("pantalla-login").classList.contains("oculto")
        && ![...document.querySelectorAll(".modal-fondo")].some(m => m.classList.contains("abierto"));   // no mover nada bajo una ventana
}

// Mantiene los nodos que no cambiaron, incluidos los controles que tienen el foco.
function conciliarAgenda(destino, nuevo) {
    const clave = nodo => nodo.dataset.citaId || nodo.dataset.grupo || nodo.className || nodo.tagName;
    const anteriores = new Map([...destino.children].map(n => [clave(n), n]));
    const siguientes = [...nuevo.children];
    const conservar = new Set(siguientes.map(clave));
    for (const [id, nodo] of anteriores) if (!conservar.has(id)) nodo.remove();
    let posicion = destino.firstElementChild;
    for (const siguiente of siguientes) {
        const previo = anteriores.get(clave(siguiente));
        if (!previo) {
            destino.insertBefore(siguiente, posicion);
            continue;
        }
        if (previo !== posicion) destino.insertBefore(previo, posicion);
        posicion = previo.nextElementSibling;
        if (previo.matches(".agenda-grupo, details")) conciliarAgenda(previo, siguiente);
        else if (!previo.isEqualNode(siguiente)) previo.replaceWith(siguiente);
    }
}

function repintarAgenda(lista, contenido) {
    const foco = document.activeElement;
    const id = foco.closest("[data-cita-id]")?.dataset.citaId;
    const historial = lista.querySelector("details[open]");
    const abiertos = [...lista.querySelectorAll('[aria-expanded="true"]')].map(b => b.closest("[data-cita-id]").dataset.citaId);
    const plantilla = document.createElement("template");
    plantilla.innerHTML = contenido;
    const nuevo = plantilla.content;
    for (const cita of abiertos) {
        const boton = nuevo.querySelector(`[data-cita-id="${cita}"] [data-panel-action="agenda-ver-mas"]`);
        if (boton) verMasCita(boton);
    }
    const animar = lista.querySelector(".agenda-resumen") && !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const tarjetas = () => [...lista.querySelectorAll("[data-cita-id], .agenda-historial summary")];
    const posiciones = new Map();
    if (animar) for (const tarjeta of tarjetas()) {
        const rect = tarjeta.getBoundingClientRect();
        if (rect.height) posiciones.set(tarjeta.dataset.citaId, rect.top);
    }
    const scroll = window.scrollY;
    conciliarAgenda(lista, nuevo);
    const tarjeta = id => lista.querySelector(`[data-cita-id="${id}"]`);
    const detalles = lista.querySelector("details");
    if (historial && detalles) detalles.open = true;
    if (window.scrollY !== scroll) window.scrollTo({ top: scroll, behavior: "instant" });
    if (animar) for (const nodo of tarjetas()) {
        const rect = nodo.getBoundingClientRect();
        if (!rect.height || rect.bottom < 0 || rect.top > innerHeight) continue;
        const antes = posiciones.get(nodo.dataset.citaId);
        const salto = antes === undefined ? 8 : Math.round(antes - rect.top);
        if (!salto || !nodo.animate) continue;
        const desde = Math.max(-96, Math.min(96, salto));
        nodo.animate([{ transform: `translateY(${desde}px)`, opacity: antes === undefined ? 0 : 1 },
                      { transform: "translateY(0)", opacity: 1 }], { duration: 190, easing: "ease-out" });
    }
    if (foco.isConnected && document.activeElement === foco) return;
    const fecha = document.getElementById("agenda-fecha");
    if (id) {
        const actual = tarjeta(id);
        const botones = actual?.querySelectorAll("[data-panel-action]") || [];
        const destino = foco.dataset.panelAction
            ? [...botones].find(b => b.dataset.panelAction === foco.dataset.panelAction)
            : actual?.querySelector(foco.matches("a[href^='tel:']") ? "a[href^='tel:']" : ".acciones a");
        const visible = destino?.getClientRects().length ? destino : actual?.querySelector(".acciones button");
        (visible?.getClientRects().length ? visible : fecha).focus({ preventScroll: true });
    } else if (foco.tagName === "SUMMARY" && foco.closest(".agenda-historial")) {
        (detalles?.querySelector("summary") || fecha).focus({ preventScroll: true });
    }
}

function registrarLecturaAgenda() {
    _ultimaLectura = new Date();
    document.getElementById("agenda-lectura").textContent = "Citas actualizadas a las " + horaLecturaAgenda(_ultimaLectura);
    _fallosAgenda = 0;
    document.getElementById("agenda-desactualizada").hidden = true;
}

// Conserva las citas visibles y advierte si fallan dos lecturas seguidas.
async function actualizarAgenda() {
    if (!_sePuedeActualizar()) return;
    if (sesionCachePanel.suscripcion && sesionCachePanel.suscripcion.hoy !== hoyMX(CENTRO_MX)) {
        const anterior = sesionCachePanel;
        try {
            const yo = await leerCachePanel("/yo", { forzar: true });
            if (!cachePanelVigente(anterior) || !_sePuedeActualizar()) return;
            pintarFichaPanel(yo);
        } catch {
            if (!cachePanelVigente(anterior)) return;
        }
    }
    if (!sesionCachePanel.fechaManual && _fechaAgenda() !== hoyMX()) return hoyAgenda();
    const fecha = _fechaAgenda();
    const prestador = document.getElementById("agenda-prestador").value;
    const peticion = _agendaReq;
    const refresco = ++_refrescoAgenda;
    if (!sesionCachePanel.planVencido) cargarHorasLibresAgenda({ silencioso: true });
    const sesion = sesionCachePanel;
    const vigente = () => peticion === _agendaReq && refresco === _refrescoAgenda && cachePanelVigente(sesion);
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}` + (prestador ? `&prestador_id=${prestador}` : ""));
        // Mientras llegaba la respuesta el dueño pudo cambiar de día o abrir algo
        if (!vigente() || !_sePuedeActualizar()) return;
        ++_agendaReq;  // Una lectura manual más antigua tampoco debe reemplazar esta respuesta.
        recibirAgenda(sesion, fecha + "/" + prestador, citas);
    } catch (e) {
        if (!vigente() || !_ultimaLectura || ++_fallosAgenda < 2) return;
        avisarAgendaDesactualizada();
    }
}

setTimeout(() => {
    actualizarAgenda();
    setInterval(actualizarAgenda, SEGUNDOS_ACTUALIZAR * 1000);
}, (5 + Math.random() * (SEGUNDOS_ACTUALIZAR - 5)) * 1000);
document.addEventListener("visibilitychange", actualizarAgenda);
if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", e => {
    if (e.data === "cita-nueva") actualizarAgenda();
});


// ───────── Citas afectadas al cambiar un horario o desactivar a alguien ─────────
// No se cancelan solas: se listan y el dueño decide desde la agenda de ese día.
function mostrarAfectadas(citas, explicacion) {
    if (!citas || !citas.length) return;
    document.getElementById("afe-titulo").textContent =
        citas.length === 1 ? "1 cita afectada" : `${citas.length} citas afectadas`;
    document.getElementById("afe-texto").textContent = explicacion;
    document.getElementById("afe-lista").innerHTML = citas.map(c => `
        <div class="d-flex justify-content-between align-items-center gap-2 border-bottom py-2">
            <div>
                <div class="fw-bold">${esc(c.cliente_nombre)}</div>
                <div class="small">${esc(fechaLarga(c.fecha))} · ${_hora12Cita(c.hora_inicio)}</div>
            </div>
            <button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-ver-afectada" data-fecha="${esc(c.fecha)}">Ver</button>
        </div>`).join("");
    abrirModal("modal-afectadas");
}

function verCitaAfectada(fecha) {
    cerrarModal("modal-afectadas");
    sesionCachePanel.fechaManual = true;
    document.getElementById("agenda-fecha").value = fecha;
    document.getElementById("agenda-prestador").value = "";
    irA("agenda");
}