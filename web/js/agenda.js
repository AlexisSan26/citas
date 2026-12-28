// Pantalla de agenda: citas de un día, con acciones para el dueño.
let _agendaReq = 0;  // descarta respuestas viejas si el dueño cambia de día rápido
let _contenidoAgenda = "";
let _ultimaLectura = null;
let _fallosAgenda = 0;
let _refrescoAgenda = 0;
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
    const sesion = sesionCachePanel;
    if (!sesion.fechaManual || !campo.value) campo.value = hoyMX();
    if (sesion.planVencido) document.getElementById("agenda-prestador").value = "";
    alternarCalendarioAgenda(false, false);
    limpiarHorasAgenda();
    cargarAgenda({ actualizarHoras: false });
    if (sesion.planVencido) return;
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
    const completo = sesion.onboarding === true;
    const catalogo = leerVariosCachePanel(rutas);
    cargarOnboarding(catalogo);
    try {
        const [prestadores, servicios] = await catalogo;
        if (!cachePanelVigente(sesion) || document.body.dataset.pantalla !== "agenda") return;
        if (!pintado || JSON.stringify(pintado) !== JSON.stringify([prestadores, servicios])) pintar(prestadores, servicios);
        if (completo && sesion.onboarding === null) cargarOnboarding(catalogo);
    } catch (e) {
        if (!pintado && cachePanelVigente(sesion)) document.getElementById("agenda-horas-estado").textContent = e.message;
    }
}

let _onboardingReq = 0;
async function cargarOnboarding(catalogo) {
 const panel = document.getElementById("onboarding-panel");
 const sesion = sesionCachePanel;
 if (!panel || !cachePanelVigente(sesion)) return;
 if (sesion.onboarding === true) { panel.hidden = true; return; }
 const req = ++_onboardingReq;
 const revision = sesion.onboarding ||= {};
 try {
  const datos = revision.peticion ||= (async () => {
      const [[prestadores, servicios], apariencia] = await Promise.all([
          catalogo || leerVariosCachePanel(CATALOGO_PANEL.slice(0, 2)),
          leerCachePanel("/panel/apariencia"),
      ]);
      const activos = prestadores.filter(p => p.activo);
      return { activos, servicios, apariencia, yo: fichaPanel() };
  })();
  const { activos, servicios, apariencia, yo } = await datos;
  if (req !== _onboardingReq || !cachePanelVigente(sesion) || sesion.onboarding !== revision) return;
  const custom=!!(apariencia&&(apariencia.logo_url||apariencia.portada_url||apariencia.mensaje_bienvenida||apariencia.whatsapp||apariencia.instagram||apariencia.direccion||(apariencia.plantilla&&apariencia.plantilla!=="clasica")||(apariencia.color_principal&&apariencia.color_principal.toLowerCase()!=="#b8891a")||(apariencia.color_fondo&&apariencia.color_fondo.toLowerCase()!=="#ffffff")||(apariencia.tema&&apariencia.tema!=="claro")));
  const tasks=[{ok:servicios.some(x=>x.activo),title:"Agrega tus servicios",desc:"Define qué ofreces, precio y duración.",dest:"servicios",icon:"bi-card-checklist"},{ok:activos.length>0,title:"Agrega a tu equipo",desc:"Registra quién atenderá las citas.",dest:"prestadores",icon:"bi-people"},{ok:activos.length>0&&activos.every(p=>p.tiene_horario),title:"Configura los horarios",desc:"Define al menos un horario por persona activa.",dest:"horarios",icon:"bi-clock"},{ok:custom,title:"Personaliza tu página",desc:"Añade imagen, contacto o mensaje de bienvenida.",dest:"apariencia",icon:"bi-palette"},{ok:!!(yo&&yo.slug),title:"Enlace de reservas",desc:"Tu enlace está disponible para compartir con tus clientes.",dest:"enlace",icon:"bi-link-45deg"}];
  const done=tasks.filter(x=>x.ok).length;if(done===5){sesion.onboarding=true;panel.hidden=true;return}panel.hidden=false;document.getElementById("onboarding-progreso").textContent=done+" de 5";
  document.getElementById("onboarding-lista").innerHTML=tasks.map(x=>`<div class="onboarding-tarea ${x.ok?"completa":""}"><span class="onboarding-icono"><i class="bi ${x.ok?"bi-check2-circle":x.icon}" aria-hidden="true"></i></span><span class="onboarding-contenido"><strong>${esc(x.title)}</strong><small>${esc(x.desc)}</small></span>${x.ok?'<span class="onboarding-estado">Listo</span>':`<button class="btn btn-sm btn-outline-dark" type="button" data-panel-action="onboarding-ir" data-destino="${x.dest}">Configurar</button>`}</div>`).join("");
  if(yo&&yo.slug){const compartir=document.createElement("button");compartir.type="button";compartir.className="btn btn-outline-primary btn-sm mt-2";compartir.innerHTML='<i class="bi bi-share" aria-hidden="true"></i> Ver mi enlace y compartirlo';compartir.addEventListener("click",()=>irA("enlace"));document.getElementById("onboarding-lista").appendChild(compartir)}
 }catch(e){if(req!==_onboardingReq || !cachePanelVigente(sesion) || sesion.onboarding !== revision)return;panel.hidden=false;document.getElementById("onboarding-progreso").textContent="Pendiente";document.getElementById("onboarding-lista").innerHTML='<div role="status">No pudimos revisar la configuración. <button type="button" class="btn btn-sm btn-outline-dark" data-panel-action="onboarding-reintentar">Reintentar</button></div>'}
 finally { delete revision.peticion; }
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

async function cargarAgenda({ actualizarHoras = true, sincronizarPersona = false } = {}) {
    const lista = document.getElementById("agenda-lista");
    const fecha = _fechaAgenda();
    const titulo = fechaLarga(fecha);
    document.getElementById("agenda-titulo-fecha").textContent = titulo.charAt(0).toUpperCase() + titulo.slice(1);
    pintarCalendarioAgenda(fecha);
    if (actualizarHoras && !sesionCachePanel.planVencido) {
        if (sincronizarPersona) elegirServicioLibreAgenda(document.getElementById("agenda-prestador").value);
        else cargarHorasLibresAgenda();
    }
    const prestador = document.getElementById("agenda-prestador").value;
    const sesion = sesionCachePanel;
    const peticion = ++_agendaReq;
    _ultimaLectura = null;
    document.getElementById("agenda-lectura").textContent = "";
    _fallosAgenda = 0;
    document.getElementById("agenda-desactualizada").hidden = true;
    mostrarAvisoProximaCita(fecha, []);
    lista.innerHTML = '<div class="vacio">Cargando…</div>';
    try {
        const citas = await api(`/panel/agenda?fecha=${fecha}` + (prestador ? `&prestador_id=${prestador}` : ""));
        if (peticion !== _agendaReq || !cachePanelVigente(sesion)) return;
        _citasAgenda = citas;
        mostrarAvisoProximaCita(fecha, citas);
        _contenidoAgenda = _htmlAgenda(fecha, citas, sesion.planVencido);
        lista.innerHTML = _contenidoAgenda;
        registrarLecturaAgenda();
    } catch (e) {
        if (peticion !== _agendaReq || !cachePanelVigente(sesion)) return;
        lista.innerHTML = htmlEstadoError(e.message, "agenda");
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
        if (c.estado !== "activa") return false;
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
        timeZone: "America/Mexico_City", hour: "2-digit", minute: "2-digit", hour12: false,
    });
    const cita = proximaCitaPorAvisar(citas, fecha, hoyMX(), hora);
    const texto = cita ? `Próxima en 15 minutos o menos: ${cita.cliente_nombre} · ${_hora12Cita(cita.hora_inicio)}` : "";
    aviso.hidden = !cita;
    if (aviso.textContent !== texto) aviso.textContent = texto;
}

function _citaYaEmpezo(c, fecha, ahora) {
    const hoy = hoyMX();
    return fecha < hoy || (fecha === hoy && c.hora_inicio <= ahora);
}

function _citaYaTermino(c, fecha, ahora) {
    const hoy = hoyMX();
    return fecha < hoy || (fecha === hoy && c.hora_fin <= ahora);
}

function _htmlAgenda(fecha, citas, planVencido = false) {
    const ahora = new Date().toLocaleTimeString("en-GB", { timeZone: "America/Mexico_City", hour: "2-digit", minute: "2-digit", hour12: false });
    const porHora = [...citas].sort((a, b) => a.hora_inicio.localeCompare(b.hora_inicio));
    const abiertas = porHora.filter(c => c.estado === "activa");
    const proximas = abiertas.filter(c => !_citaYaEmpezo(c, fecha, ahora));
    const enCurso = abiertas.filter(c => _citaYaEmpezo(c, fecha, ahora) && !_citaYaTermino(c, fecha, ahora));
    const pendientes = abiertas.filter(c => _citaYaTermino(c, fecha, ahora));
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
        const pendienteCierre = c.estado === "activa" && _citaYaTermino(c, fecha, ahora);
        const enCurso = c.estado === "activa" && !pendienteCierre && _citaYaEmpezo(c, fecha, ahora);
        const etiquetaEstado = pendienteCierre ? "Pendiente de cierre" : enCurso ? "En curso"
            : c.estado === "activa" ? "Próxima" : ETIQUETA_ESTADO[c.estado] || c.estado;
        const chip = pendienteCierre ? "pendiente" : enCurso ? "curso" : c.estado;
        const telVisible = tel.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
        // A la vista solo lo de diario; lo que se usa poco (y lo que borra) queda detrás de «Más».
        const acciones = planVencido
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
                    ${fecha < hoyMX() ? '<small>Cierra esta cita y crea otra para una nueva fecha.</small>' :
                        `<button class="btn btn-outline-dark btn-sm" data-panel-action="agenda-mover-cita" data-id="${c.id}">Cambiar hora</button>`}
                    <button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-cambiar-estado" data-id="${c.id}" data-estado="no_llego">No llegó</button>` : ""}
                <button class="btn btn-outline-danger btn-sm" data-panel-action="agenda-cancelar" data-id="${c.id}">Cancelar cita</button>
                ${tel ? `<button class="btn btn-outline-secondary btn-sm" data-panel-action="agenda-bloquear" data-id="${c.id}"><i class="bi bi-shield-lock" aria-hidden="true"></i> Bloquear número</button>` : ""}
            </div>`;
        return `
        <div data-cita-id="${c.id}" class="tarjeta ${c.estado === "cancelada" ? "inactiva" : ""}">
            <div class="tarjeta-fila">
                <div>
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
        <section class="agenda-grupo">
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
    const cita = _citasAgenda.find(c => c.id === id);   // para ofrecer avisar al cliente si se cancela
    const cliente = cita?.cliente_nombre || `Cita #${id}`;
    if (estado === "no_llego" && !confirm(`¿Marcar a ${cita ? cita.cliente_nombre : "este cliente"} como «no llegó»? Después solo podrás cambiarla a «completada».`)) return;
    try {
        await api(`/panel/citas/${id}/estado`, "PUT", { estado });
    } catch (e) {
        if (!mismaSesion()) return;
        mostrarToast(`${e.incierto ? "No se confirmó el cambio en" : "Error al actualizar"} la cita de ${cliente}. ${e.message}`, true);
        cargarAgenda();
        return;
    }
    if (!mismaSesion()) return;
    mostrarToast(`${MENSAJE_ESTADO[estado]} · ${cliente}`);
    cargarAgenda();
    if (mismaVentana() && estado === "cancelada" && cita) ofrecerAvisoCliente("cancelada", cita);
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
    let datos = null;
    if (corregir) {
        const numero = prompt(`WhatsApp de ${cita.cliente_nombre}. Verifica con el cliente y escribe los 10 dígitos correctos.`, cita.cliente_telefono);
        if (numero === null) return;
        const telefono = numero.replace(/\D/g, "");
        if (telefono.length !== 10) return mostrarToast("Escribe los 10 dígitos del WhatsApp.", true);
        datos = { telefono, token_actual: cita.token };
    }
    const cambio = datos ? `Cambiar el WhatsApp de ${cita.cliente_nombre} a +52 ${datos.telefono}. ` : "";
    if (!confirm(cambio + "El enlace anterior dejará de funcionar. ¿Generar uno nuevo para el cliente?")) return;
    boton.disabled = true;
    try {
        const { slug, token } = await api(`/panel/citas/${id}/renovar-enlace`, "POST", datos);
        if (!cachePanelVigente(sesion)) return;
        _citasRecordatorios = [];
        document.getElementById("rec-lista").replaceChildren();
        if (document.body.dataset.pantalla === "recordatorios") abrirRecordatorios();
        const url = new URL(urlDeNegocio(slug));
        url.hash = "t=" + encodeURIComponent(token);
        try {
            await navigator.clipboard.writeText(url.href);
            mostrarToast("Enlace renovado y copiado. Compártelo solo con el cliente.");
        } catch {
            prompt("Copia el nuevo enlace privado para el cliente", url.href);
        }
        cargarAgenda();
    } catch (e) {
        mostrarToast(e.message, true);
    } finally {
        boton.disabled = false;
    }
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
        && ![...document.querySelectorAll(".modal-fondo")].some(m => m.classList.contains("abierto"));   // no mover nada bajo una ventana
}

function repintarAgenda(lista, contenido) {
    const foco = document.activeElement;
    const id = foco.closest("[data-cita-id]")?.dataset.citaId;
    const historial = lista.querySelector("details[open]");
    const abiertos = [...lista.querySelectorAll('[aria-expanded="true"]')].map(b => b.closest("[data-cita-id]").dataset.citaId);
    lista.innerHTML = contenido;
    const tarjeta = id => lista.querySelector(`[data-cita-id="${id}"]`);
    const detalles = lista.querySelector("details");
    if (historial && detalles) detalles.open = true;
    for (const cita of abiertos) {
        const boton = tarjeta(cita)?.querySelector('[data-panel-action="agenda-ver-mas"]');
        if (boton) verMasCita(boton);
    }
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
    if (!sesionCachePanel.fechaManual && _fechaAgenda() !== hoyMX()) return hoyAgenda();
    const lista = document.getElementById("agenda-lista");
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
        const contenido = _htmlAgenda(fecha, citas, sesion.planVencido);
        _citasAgenda = citas;
        mostrarAvisoProximaCita(fecha, citas);
        if (contenido !== _contenidoAgenda || !lista.querySelector(".agenda-resumen")) {
            _contenidoAgenda = contenido;
            repintarAgenda(lista, contenido);
        }
        registrarLecturaAgenda();
    } catch (e) {
        if (!vigente() || !_ultimaLectura || ++_fallosAgenda < 2) return;
        document.getElementById("agenda-ultima-hora").textContent = horaLecturaAgenda(_ultimaLectura);
        document.getElementById("agenda-desactualizada").hidden = false;
    }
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
    sesionCachePanel.fechaManual = true;
    document.getElementById("agenda-fecha").value = fecha;
    document.getElementById("agenda-prestador").value = "";
    irA("agenda");
}