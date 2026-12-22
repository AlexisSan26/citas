// Pantalla de agenda: citas de un día, con acciones para el dueño.
let _agendaReq = 0;  // descarta respuestas viejas si el dueño cambia de día rápido
let _citasAgenda = [];  // las usa agendar.js para mover una cita

const ETIQUETA_ESTADO = { activa: "Activa", cancelada: "Cancelada", no_llego: "No llegó", completada: "Completada" };

function dinero(n) {  // también la usa servicios.js
    return Number(n).toLocaleString("es-MX", { style: "currency", currency: "MXN", minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

function _fechaAgenda() {
    return document.getElementById("agenda-fecha").value || hoyMX();
}

async function abrirAgenda() {
    const campo = document.getElementById("agenda-fecha");
    if (!campo.value) campo.value = hoyMX();
    await _llenarPrestadoresAgenda();
    cargarOnboarding();
    cargarAgenda();
}

async function _llenarPrestadoresAgenda() {
    const sel = document.getElementById("agenda-prestador");
    const elegido = sel.value;
    try {
        const prestadores = await api("/panel/prestadores");
        sel.innerHTML = '<option value="">Todo el equipo</option>' + prestadores.map(p =>
            `<option value="${p.id}">${esc(p.nombre)}${p.activo ? "" : " (inactivo)"}</option>`).join("");
        sel.value = elegido;
    } catch (e) { /* el filtro es opcional: la agenda se carga igual */ }
}


let _onboardingReq=0;
async function cargarOnboarding(){
 const panel=document.getElementById("onboarding-panel");if(!panel)return;const req=++_onboardingReq;
 try{
  const [servicios,prestadores,apariencia,yo]=await Promise.all([api("/panel/servicios"),api("/panel/prestadores"),api("/panel/apariencia"),api("/yo")]);
  const activos=prestadores.filter(p=>p.activo),horarios=await Promise.all(activos.map(p=>api(`/panel/prestadores/${p.id}/horarios`)));
  if(req!==_onboardingReq)return;
  const custom=!!(apariencia&&(apariencia.logo_url||apariencia.portada_url||apariencia.mensaje_bienvenida||apariencia.whatsapp||apariencia.instagram||apariencia.direccion||(apariencia.plantilla&&apariencia.plantilla!=="clasica")||(apariencia.color_principal&&apariencia.color_principal.toLowerCase()!=="#b8891a")||(apariencia.color_fondo&&apariencia.color_fondo.toLowerCase()!=="#ffffff")||(apariencia.tema&&apariencia.tema!=="claro")));
  const tasks=[{ok:servicios.some(x=>x.activo),title:"Agrega tus servicios",desc:"Define qué ofreces, precio y duración.",dest:"servicios",icon:"bi-scissors"},{ok:activos.length>0,title:"Agrega a tu equipo",desc:"Registra quién atenderá las citas.",dest:"prestadores",icon:"bi-people"},{ok:activos.length>0&&horarios.length===activos.length&&horarios.every(h=>Array.isArray(h)&&h.length),title:"Configura los horarios",desc:"Define al menos un horario por persona activa.",dest:"horarios",icon:"bi-clock"},{ok:custom,title:"Personaliza tu página",desc:"Añade imagen, contacto o mensaje de bienvenida.",dest:"apariencia",icon:"bi-palette"},{ok:!!(yo&&yo.slug),title:"Enlace de reservas",desc:"Tu enlace está disponible para compartir con tus clientes.",dest:"enlace",icon:"bi-link-45deg"}];
  const done=tasks.filter(x=>x.ok).length;if(done===5){panel.hidden=true;return}panel.hidden=false;document.getElementById("onboarding-progreso").textContent=done+" de 5";
  document.getElementById("onboarding-lista").innerHTML=tasks.map(x=>`<div class="onboarding-tarea ${x.ok?"completa":""}"><span class="onboarding-icono"><i class="bi ${x.ok?"bi-check2-circle":x.icon}" aria-hidden="true"></i></span><span class="onboarding-contenido"><strong>${esc(x.title)}</strong><small>${esc(x.desc)}</small></span>${x.ok?'<span class="onboarding-estado">Listo</span>':`<button class="btn btn-sm btn-outline-dark" type="button" data-panel-action="onboarding-ir" data-destino="${x.dest}">Configurar</button>`}</div>`).join("");
  if(yo&&yo.slug){const compartir=document.createElement("button");compartir.type="button";compartir.className="btn btn-outline-primary btn-sm mt-2";compartir.innerHTML='<i class="bi bi-share" aria-hidden="true"></i> Ver mi enlace y compartirlo';compartir.addEventListener("click",()=>irA("enlace"));document.getElementById("onboarding-lista").appendChild(compartir)}
 }catch(e){if(req!==_onboardingReq)return;panel.hidden=false;document.getElementById("onboarding-progreso").textContent="Pendiente";document.getElementById("onboarding-lista").innerHTML='<div role="status">No pudimos revisar la configuración. <button type="button" class="btn btn-sm btn-outline-dark" data-panel-action="onboarding-reintentar">Reintentar</button></div>'}
}

// Tira de días tocable: desde ayer hasta dos semanas después (la usa también la ventana de nueva cita).
function htmlTiraDias(desde, cuantos, elegido, funcion) {
    const hoy = hoyMX();
    return Array.from({ length: cuantos }, (_, i) => {
        const f = sumarDias(desde, i);
        const d = new Date(f + "T12:00:00Z");
        const nombre = f === hoy ? "hoy" : d.toLocaleDateString("es-MX", { weekday: "short", timeZone: "UTC" }).replace(".", "");
        return `<button type="button" class="dia-ficha ${f === elegido ? "activo" : ""}" aria-pressed="${f === elegido}"
                    aria-label="${esc(fechaLarga(f))}" ${funcion === "irADiaAgenda" ? `data-panel-action="agenda-ir-dia" data-fecha="${f}"` : `data-accion="elegirDiaCita" data-fecha="${f}"`}><small>${nombre}</small><b>${d.getUTCDate()}</b></button>`;
    }).join("");
}

function irADiaAgenda(fecha) {
    document.getElementById("agenda-fecha").value = fecha;
    cargarAgenda();
}

function _pintarTiraAgenda(fecha) {
    const hoy = hoyMX();
    const ayer = sumarDias(hoy, -1);
    const desde = fecha >= ayer && fecha <= sumarDias(hoy, 13) ? ayer : sumarDias(fecha, -1);
    const tira = document.getElementById("agenda-dias");
    tira.innerHTML = htmlTiraDias(desde, 15, fecha, "irADiaAgenda");
    const activo = tira.querySelector(".activo");
    if (activo) tira.scrollLeft = activo.offsetLeft - tira.offsetLeft - activo.offsetWidth;
}

async function cargarAgenda() {
    const lista = document.getElementById("agenda-lista");
    const fecha = _fechaAgenda();
    _pintarTiraAgenda(fecha);
    const prestador = document.getElementById("agenda-prestador").value;
    const peticion = ++_agendaReq;
    lista.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}` + (prestador ? `&prestador_id=${prestador}` : ""));
        if (peticion !== _agendaReq) return;
        _citasAgenda = citas;
        lista.innerHTML = _htmlAgenda(fecha, citas);
    } catch (e) {
        if (peticion !== _agendaReq) return;
        lista.innerHTML = htmlEstadoError(e.message, "agenda");
    }
}

function _citaYaEmpezo(c, fecha, ahora) {
    const hoy = hoyMX();
    return fecha < hoy || (fecha === hoy && c.hora_inicio < ahora);
}

function _citaYaTermino(c, fecha, ahora) {
    const hoy = hoyMX();
    return fecha < hoy || (fecha === hoy && c.hora_fin <= ahora);
}

function _htmlAgenda(fecha, citas) {
    const ahora = new Date().toLocaleTimeString("en-GB", { timeZone: "America/Mexico_City", hour: "2-digit", minute: "2-digit", hour12: false });
    const ordenadas = [...citas].sort((a, b) => {
        const grupo = c => _citaYaTermino(c, fecha, ahora) ? 2 : _citaYaEmpezo(c, fecha, ahora) ? 1 : 0;
        return grupo(a) - grupo(b) || a.hora_inicio.localeCompare(b.hora_inicio);
    });
    const pendientesCierre = citas.filter(c => c.estado === "activa" && _citaYaTermino(c, fecha, ahora)).length;
    const activas = citas.filter(c => c.estado === "activa").length;
    const completadas = citas.filter(c => c.estado === "completada").length;
    const noLlegaron = citas.filter(c => c.estado === "no_llego").length;
    const siguiente=ordenadas.find(c=>c.estado==="activa"&&!_citaYaEmpezo(c, fecha, ahora));
    const cabecera = `<div class="agenda-fecha-label">${esc(fechaLarga(fecha).replace(/^./, l => l.toUpperCase()))}</div><div class="agenda-resumen" aria-label="Resumen de citas del día"><div class="agenda-metrica"><strong>${activas}</strong><span>Por atender</span></div><div class="agenda-metrica"><strong>${completadas}</strong><span>Completadas</span></div><div class="agenda-metrica"><strong>${noLlegaron}</strong><span>No llegaron</span></div><div class="agenda-metrica"><strong>${pendientesCierre}</strong><span>Pend. cierre</span></div></div>${siguiente?`<div class="agenda-siguiente"><i class="bi bi-clock-history" aria-hidden="true"></i><span><small>Siguiente cita</small><strong>${_hora12Cita(siguiente.hora_inicio)} · ${esc(siguiente.cliente_nombre)}</strong></span></div>`:""}`;
    if (!citas.length) return cabecera + '<div class="vacio">No hay citas este día<br><button class="btn btn-outline-dark mt-3" data-panel-action="agenda-mover-dia" data-dias="1">Ver el día siguiente</button></div>';

    return cabecera + ordenadas.map(c => {
        const tel = esc(c.cliente_telefono);
        const pendienteCierre = c.estado === "activa" && _citaYaTermino(c, fecha, ahora);
        const etiquetaEstado = pendienteCierre ? "Pendiente de cierre" : ETIQUETA_ESTADO[c.estado] || c.estado;
        const telVisible = tel.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
        // A la vista solo lo de diario; lo que se usa poco (y lo que borra) queda detrás de «Más».
        const acciones = c.estado !== "activa" ? _htmlCorregirEstado(c) : `
            <div class="acciones">
                ${tel ? `<a class="btn btn-success btn-sm" href="https://wa.me/52${tel}" target="_blank" rel="noopener"><i class="bi bi-whatsapp" aria-hidden="true"></i> WhatsApp</a>` : ""}
                <button class="btn btn-outline-success btn-sm" data-panel-action="agenda-completar" data-id="${c.id}"><i class="bi bi-check2-circle" aria-hidden="true"></i> Completada</button>
                <button class="btn btn-outline-secondary btn-sm" aria-expanded="false" data-panel-action="agenda-ver-mas"><i class="bi bi-three-dots" aria-hidden="true"></i> Más</button>
            </div>
            <div class="acciones acciones-mas oculto">
                <button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-mover-cita" data-id="${c.id}">Cambiar hora</button>
                <button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="no_llego">No llegó</button>
                <button class="btn btn-outline-danger btn-sm" data-panel-action="agenda-cancelar" data-id="${c.id}">Cancelar cita</button>
                ${tel ? `<button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-bloquear" data-id="${c.id}"><i class="bi bi-shield-lock" aria-hidden="true"></i> Bloquear número</button>` : ""}
            </div>`;
        return `
        <div class="tarjeta ${c.estado === "cancelada" ? "inactiva" : ""}">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-hora">${_hora12Cita(c.hora_inicio)} – ${_hora12Cita(c.hora_fin)}</div>
                    <div class="tarjeta-titulo">${esc(c.cliente_nombre)}</div>
                    <div class="tarjeta-detalle">${esc(c.servicio)} · ${esc(c.prestador)} · ${dinero(c.precio)}</div>
                    ${c.extras && c.extras.length ? `<div class="tarjeta-detalle">Extras: ${c.extras.map(e => esc(e.nombre)).join(", ")}</div>` : ""}
                    ${tel ? `<div class="tarjeta-detalle"><i class="bi bi-telephone" aria-hidden="true"></i> <a href="tel:+52${tel}">${telVisible}</a></div>` : ""}
                </div>
                <span class="chip chip-${esc(c.estado)}">${esc(etiquetaEstado)}</span>
            </div>${acciones}
        </div>`;
    }).join("");
}

// Una cita marcada por error se puede corregir entre «no llegó» y «completada» (no vuelve a activa).
function _htmlCorregirEstado(c) {
    if (c.estado === "no_llego") return `<div class="acciones"><button class="btn btn-outline-success btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="completada">Corregir: sí asistió</button></div>`;
    if (c.estado === "completada") return `<div class="acciones"><button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="no_llego">Corregir: no llegó</button></div>`;
    return "";
}

function moverDiaAgenda(dias) {
    document.getElementById("agenda-fecha").value = sumarDias(_fechaAgenda(), dias);
    cargarAgenda();
}

function hoyAgenda() {
    document.getElementById("agenda-fecha").value = hoyMX();
    cargarAgenda();
}

const MENSAJE_ESTADO = {
    no_llego: "Marcada como «no llegó»",
    completada: "Marcada como completada",
    cancelada: "Cita cancelada",
};

async function cambiarEstadoCita(id, estado) {
    const cita = _citasAgenda.find(c => c.id === id);   // para ofrecer avisar al cliente si se cancela
    if (estado === "no_llego" && !confirm(`¿Marcar a ${cita ? cita.cliente_nombre : "este cliente"} como «no llegó»? Después solo podrás cambiarla a «completada».`)) return;
    try {
        await api(`/panel/citas/${id}/estado`, "PUT", { estado });
        mostrarToast(MENSAJE_ESTADO[estado]);
        if (estado === "cancelada" && cita) ofrecerAvisoCliente("cancelada", cita);
    } catch (e) {
        mostrarToast(e.message, true);
    }
    cargarAgenda();
}

function verMasCita(boton) {
    const abierto = !boton.closest(".tarjeta").querySelector(".acciones-mas").classList.toggle("oculto");
    boton.setAttribute("aria-expanded", abierto);
    boton.innerHTML = abierto ? '<i class="bi bi-chevron-up" aria-hidden="true"></i> Menos' : '<i class="bi bi-three-dots" aria-hidden="true"></i> Más';
}

function completarCita(id) {
    const cita = _citasAgenda.find(c => c.id === id);
    if (confirm(`¿Marcar la cita de ${cita ? cita.cliente_nombre : "este cliente"} como completada?`)) cambiarEstadoCita(id, "completada");
}

function cancelarCitaPanel(id) {
    if (!confirm("¿Cancelar esta cita? La hora quedará libre para otros clientes.")) return;
    cambiarEstadoCita(id, "cancelada");
}

// ───────── La agenda se actualiza sola ─────────
// Cada 45 segundos, al volver a la app y al llegar un aviso. Solo con la agenda a la vista.
const SEGUNDOS_ACTUALIZAR = 45;

function _sePuedeActualizar() {
    return !document.hidden
        && document.body.dataset.pantalla === "agenda"
        && document.getElementById("pantalla-login").classList.contains("oculto")
        && ![...document.querySelectorAll(".modal-fondo")].some(m => m.classList.contains("abierto"))   // no mover nada bajo una ventana
        && !document.querySelector("#agenda-lista .acciones-mas:not(.oculto)");   // ni cerrar un «Más» abierto
}

// Sin «Cargando…» ni errores: si falla, se queda lo que ya se ve y se intenta en la siguiente vuelta.
async function actualizarAgenda() {
    if (!_sePuedeActualizar()) return;
    const lista = document.getElementById("agenda-lista");
    const fecha = _fechaAgenda();
    const prestador = document.getElementById("agenda-prestador").value;
    const peticion = _agendaReq;
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}` + (prestador ? `&prestador_id=${prestador}` : ""));
        // Mientras llegaba la respuesta el dueño pudo cambiar de día o abrir algo
        if (peticion !== _agendaReq || !_sePuedeActualizar()) return;
        if (JSON.stringify(citas) === JSON.stringify(_citasAgenda) && lista.querySelector(".tarjeta")) return;
        _citasAgenda = citas;
        lista.innerHTML = _htmlAgenda(fecha, citas);
    } catch (e) { /* se reintenta solo */ }
}

setInterval(actualizarAgenda, SEGUNDOS_ACTUALIZAR * 1000);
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
    document.getElementById("agenda-fecha").value = fecha;
    document.getElementById("agenda-prestador").value = "";
    irA("agenda");
}