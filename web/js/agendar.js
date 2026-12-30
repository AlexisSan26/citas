// Ventana para anotar una cita nueva o cambiar de hora una existente.
let _ensayoCita = false;
let _porVerificarCita = null;
let _citaMover = null;   // null = cita nueva
let _srvCita = [];
let _prestCita = [];
let _extrasCita = [];
let _cotizacionCita = null;
const MAX_EXTRAS_CITA = 20;
let _horasCitaReq = 0;

const _campo = id => document.getElementById(id);

document.addEventListener("click", event => {
    const boton = event.target.closest("[data-accion]");
    if (!boton) return;
    switch (boton.dataset.accion) {
        case "elegir-servicio-cita":
            elegirServicioCita(boton.dataset.id);
            break;
        case "elegir-prestador-cita":
            elegirPrestadorCita(boton.dataset.id);
            break;
        case "elegir-hora-cita":
            elegirHoraCita(boton.dataset.hora);
            break;
        case "elegirDiaCita":
            if (/^\d{4}-\d{2}-\d{2}$/.test(boton.dataset.fecha)) elegirDiaCita(boton.dataset.fecha);
            break;
    }
});

document.addEventListener("change", event => {
    if (event.target.matches("#cit-extras-lista input")) cargarHorasCita();
});

function _prepararVentana(titulo, fecha) {
    _porVerificarCita = null;
    _campo("cit-titulo").textContent = _ensayoCita ? "Ensayo · No se guardará" : titulo;
    _campo("cit-cliente").hidden = _ensayoCita;
    _campo("btn-guardar-cita").textContent = _ensayoCita ? "Probar sin guardar" : "Guardar";
    _campo("cit-datos").classList.toggle("oculto", !!_citaMover);
    _campo("cit-fecha").min = hoyMX();
    _campo("cit-fecha").max = sumarDias(hoyMX(), _ensayoCita ? 29 : sesionCachePanel.maxDiasAdelante ?? 60);
    _campo("cit-fecha").value = fecha > hoyMX() ? fecha : hoyMX();
    _campo("cit-msg").textContent = "";
    _campo("cit-hora").value = "";
    _campo("cit-horas").innerHTML = "";
    _pintarDiasCita();
    _campo("btn-guardar-cita").disabled = false;
    abrirModal("modal-cita");
}

async function abrirNuevaCita(seleccion = {}) {
    try {
        const [servicios, prestadores, extras] = await leerVariosCachePanel(["/panel/servicios", "/panel/prestadores", "/panel/servicios/extras"]);
        _extrasCita = extras.filter(e => e.activo);
        _srvCita = serviciosReservablesPanel(servicios);
        _prestCita = prestadores.filter(p => p.activo);
    } catch (e) {
        mostrarToast(e.message, true);
        return;
    }
    _ensayoCita = !!seleccion.ensayo;
    _citaMover = null;
    const servicioValido = _srvCita.some(s => s.id === seleccion.servicio);
    _campo("cit-servicio").value = servicioValido ? seleccion.servicio : _srvCita[0]?.id ?? "";
    if (servicioValido) _campo("cit-prestador").value = seleccion.prestador;
    _pintarServiciosCita();
    _campo("cit-nombre").value = _campo("cit-telefono").value = "";
    _prepararVentana("Nueva cita", seleccion.fecha || _fechaAgenda());
    _pintarExtrasCita();
    const horaSugerida = servicioValido && _prestadoresDelServicioCita().some(p => p.id === seleccion.prestador)
        ? seleccion.hora : null;
    llenarPrestadoresCita(horaSugerida);
}

function abrirMoverCita(id) {
    _ensayoCita = false;
    _citaMover = _citasAgenda.find(c => c.id === id);
    if (!_citaMover) return;
    if (_citaMover.fecha < hoyMX()) {
        _citaMover = null;
        mostrarToast("Cierra la cita anterior y crea una nueva.", true);
        return;
    }
    _prepararVentana(`Mover cita de ${_citaMover.cliente_nombre}`, _citaMover.fecha);
    cargarHorasCita();
}

// Los campos ocultos (cit-servicio, cit-prestador, cit-hora) guardan lo que se tocó.
function _htmlFichas(lista, elegido, accion) {
    return lista.map(([valor, texto, detalle]) => `
        <button type="button" class="ficha ${String(valor) === String(elegido) ? "activo" : ""}" aria-pressed="${String(valor) === String(elegido)}"
                data-accion="${accion}" data-id="${esc(valor)}">${esc(texto)}${detalle ? `<small>${esc(detalle)}</small>` : ""}</button>`).join("");
}

function _pintarServiciosCita() {
    _campo("cit-servicios").innerHTML = _htmlFichas(
        _srvCita.map(s => [s.id, s.nombre, `${s.duracion_min} min · ${dinero(s.precio)}`]),
        _campo("cit-servicio").value, "elegir-servicio-cita");
}

function elegirServicioCita(id) {
    if (_campo("cit-servicio").value === id) return;
    _campo("cit-servicio").value = id;
    _pintarServiciosCita();
    _pintarExtrasCita();
    llenarPrestadoresCita();
}

function _pintarExtrasCita() {
    const servicio = _srvCita.find(s => s.id === Number(_campo("cit-servicio").value));
    const raiz = servicio?.padre_id ?? servicio?.id;
    const extras = _extrasCita.filter(e => e.servicio_id === raiz);
    _campo("cit-extras").classList.toggle("oculto", !extras.length);
    _campo("cit-extras-lista").innerHTML = extras.map(e => `
        <label class="d-block small mb-1">
            <input type="checkbox" value="${esc(e.id)}">
            ${esc(e.nombre)} · +${dinero(e.precio)} · +${e.duracion_min} min
        </label>`).join("");
}

function _prestadoresDelServicioCita() {
    const servicio = Number(_campo("cit-servicio").value);
    const seleccionado = _srvCita.find(s => s.id === servicio);
    return seleccionado ? _prestCita.filter(p => prestaServicioPanel(p, seleccionado)) : [];
}

function llenarPrestadoresCita(horaSugerida = null) {
    const quienes = _prestadoresDelServicioCita();
    if (!quienes.some(p => String(p.id) === _campo("cit-prestador").value)) _campo("cit-prestador").value = quienes.length ? quienes[0].id : "";
    _pintarPrestadoresCita(quienes);
    cargarHorasCita(horaSugerida);
}

function _pintarPrestadoresCita(quienes) {
    _campo("cit-prestadores").innerHTML = quienes.length
        ? _htmlFichas(quienes.map(p => [p.id, p.nombre]), _campo("cit-prestador").value, "elegir-prestador-cita")
        : '<div class="small text-muted">Nadie tiene asignado este servicio. Revísalo en «Mi equipo».</div>';
}

function elegirPrestadorCita(id) {
    _campo("cit-prestador").value = id;
    _pintarPrestadoresCita(_prestadoresDelServicioCita());
    cargarHorasCita();
}

function _pintarDiasCita() {
    _campo("cit-dias").innerHTML = htmlTiraDias(hoyMX(), 14, _campo("cit-fecha").value);
}

function elegirDiaCita(fecha) {
    _campo("cit-fecha").value = fecha;
    _pintarDiasCita();
    cargarHorasCita();
}

function _pintarHorasCita(horas) {
    const elegida = _campo("cit-hora").value;
    _campo("cit-horas").innerHTML = horas.map(h => `
        <button type="button" class="ficha ${h === elegida ? "activo" : ""}" aria-pressed="${h === elegida}" data-accion="elegir-hora-cita" data-hora="${h}">${_hora12Cita(h)}</button>`).join("");
}

function elegirHoraCita(hora) {
    _campo("cit-hora").value = hora;
    _campo("cit-msg").textContent = "";
    _campo("cit-horas").querySelectorAll("[data-accion='elegir-hora-cita']").forEach(b => {
        const seleccionada = b.dataset.hora === hora;
        b.classList.toggle("activo", seleccionada);
        b.setAttribute("aria-pressed", String(seleccionada));
    });
}

async function cargarHorasCita(horaSugerida = null) {
    const prestador = _citaMover ? _citaMover.prestador_id : _campo("cit-prestador").value;
    const servicio = _citaMover ? _citaMover.servicio_id : _campo("cit-servicio").value;
    const fecha = _campo("cit-fecha").value;
    const peticion = ++_horasCitaReq;
    const citaId = _citaMover?.id;
    _cotizacionCita = null;
    _campo("cit-total").textContent = "";
    _campo("cit-hora").value = "";   // cambió servicio, persona o día: hay que volver a tocar la hora
    _campo("cit-horas").innerHTML = "";
    _campo("cit-msg").textContent = "";
    if (!prestador || !servicio || !fecha) {
        _campo("cit-msg").textContent = "Falta elegir servicio, persona o día.";
        return;
    }
    try {
        const params = new URLSearchParams({ prestador_id: prestador, servicio_id: servicio, fecha });
        if (_ensayoCita) params.set("ensayo", "true");
        let cotizacion = null;
        if (citaId) {
            _campo("cit-horas").textContent = "Consultando horarios…";
            params.set("cita_id", citaId);
        } else {
            const extrasIds = [..._campo("cit-extras-lista").querySelectorAll("input:checked")].map(e => Number(e.value));
            if (extrasIds.length > MAX_EXTRAS_CITA) {
                _campo("cit-msg").textContent = "Puedes elegir hasta 20 extras.";
                return;
            }
            _campo("cit-total").textContent = "Calculando total…";
            cotizacion = await api("/panel/cotizar", "POST", {
                prestador_id: Number(prestador), servicio_id: Number(servicio), extras_ids: extrasIds,
            });
            if (peticion !== _horasCitaReq) return;
            if (!cotizacion.cotizacion_token) throw new Error("No se pudo verificar el precio. Intenta de nuevo.");
            params.set("cotizacion", cotizacion.cotizacion_token);
        }
        const { horas } = await api(`/panel/horas_libres?${params}`);
        if (peticion !== _horasCitaReq) return;
        _cotizacionCita = cotizacion?.cotizacion_token ?? null;
        if (cotizacion) {
            const total = `${dinero(cotizacion.precio)} · ${cotizacion.duracion_min} min`;
            _campo("cit-total").textContent = [total, cotizacion.servicio, cotizacion.prestador].filter(Boolean).join(" · ");
        }
        _pintarHorasCita(horas);
        if (horaSugerida && horas.includes(horaSugerida)) elegirHoraCita(horaSugerida);
        else if (horaSugerida) _campo("cit-msg").textContent = "Ese horario ya no está libre. Elige otra hora.";
        else if (!horas.length) _campo("cit-msg").textContent = "No hay horas libres ese día.";
    } catch (e) {
        if (peticion === _horasCitaReq) {
            _campo("cit-horas").textContent = "";
            _campo("cit-total").textContent = "";
            _campo("cit-msg").textContent = e.message;
        }
    }
}

// Si el servidor pudo guardar antes del corte de conexión, este botón solo lee.
// Nunca repetir el POST ni preparar WhatsApp a partir de una suposición.
async function verificarGuardadoCita() {
    const { mismaSesion, mismaVentana } = capturarContextoModal();
    const { fecha, hora, cita, prestador, servicio, cliente } = _porVerificarCita;
    const boton = _campo("btn-guardar-cita");
    boton.disabled = true;
    boton.textContent = "Verificando…";
    try {
        const filas = await api(`/panel/agenda?fecha=${fecha}&prestador_id=${prestador}`);
        if (!mismaSesion() || !mismaVentana()) return;
        const encontrada = filas.find(c => c.hora_inicio === hora && c.estado === "activa" &&
            (cita ? c.id === cita.id : c.servicio_id === servicio && c.cliente_nombre === cliente));
        _porVerificarCita = null;
        if (encontrada) {
            cerrarModal("modal-cita");
            _campo("agenda-fecha").value = fecha;
            sesionCachePanel.fechaManual = fecha !== hoyMX();
            cargarAgenda({ guardada: encontrada, trasCambio: true });
            mostrarToast(`La agenda muestra una cita de ${cliente} a las ${hora}. Revisa los datos.`);
            return;
        }
        _campo("cit-msg").textContent = "El cambio no aparece en la agenda. Revisa los datos antes de volver a guardar.";
        boton.textContent = "Guardar";
    } catch {
        if (!mismaSesion() || !mismaVentana()) return;
        _campo("cit-msg").textContent = "No se pudo verificar el cambio. Comprueba la agenda antes de repetirlo.";
        boton.textContent = "Verificar en agenda";
    }
    boton.disabled = false;
}

async function guardarCita() {
    const boton = _campo("btn-guardar-cita");
    if (boton.disabled) return;
    if (_porVerificarCita) return verificarGuardadoCita();
    const { mismaSesion, mismaVentana } = capturarContextoModal();
    const cita = _citaMover && { ..._citaMover };
    const msg = _campo("cit-msg");
    const fecha = _campo("cit-fecha").value;
    const hora = _campo("cit-hora").value;
    const nombre = _campo("cit-nombre").value.trim();
    const cliente = cita?.cliente_nombre || nombre;
    if (!hora) { msg.textContent = "Toca la hora de la cita."; return; }
    if (_ensayoCita) {
        msg.textContent = `Ensayo listo para el ${fecha} a las ${hora}. No se guardó ni se apartó el horario.`;
        return;
    }
    if (!cita && nombre.length < 2) { msg.textContent = "Escribe el nombre del cliente."; return; }

    const confirmarHoy = !!cita?.fecha && cita.fecha === hoyMX() && (cita.fecha !== fecha || cita.hora_inicio !== hora);
    if (confirmarHoy) {
        const vigente = contextoDialogo(() => [
            _citaMover, _citasAgenda.find(c => c.id === cita.id), sesionCachePanel.vistaAgenda,
            _campo("cit-fecha").value, _campo("cit-hora").value, _horasCitaReq,
        ]);
        if (!await pedirDecision({ titulo: "Mover cita de hoy", accion: "Mover cita", vigente,
            mensaje: `${cliente} · Hoy a las ${cita.hora_inicio}\nNueva cita · ${fecha} a las ${hora}` })
            || !vigente() || !mismaSesion() || !mismaVentana() || boton.disabled) return;
    }
    const peticion = _horasCitaReq;
    const prestador = cita?.prestador_id ?? Number(_campo("cit-prestador").value);
    const servicio = cita?.servicio_id ?? Number(_campo("cit-servicio").value);
    const vista = sesionCachePanel.vistaAgenda;
    const cambios = sesionCachePanel.cambiosAgenda ??= new Map();
    if (cita && cambios.has(cita.id)) return;
    boton.disabled = true;
    boton.textContent = "Guardando…";
    if (cita) {
        cambios.set(cita.id, { vista });
        if (vista) pintarCitasAgenda();
    }
    let resultado;
    try {
        if (cita) {
            resultado = await api(`/panel/citas/${cita.id}/reprogramar`, "PUT", { fecha, hora, version_esperada: cita.version, confirmar_hoy: confirmarHoy });
        } else {
            resultado = await api("/panel/citas", "POST", {
                prestador_id: prestador, servicio_id: servicio,
                fecha, hora, cliente_nombre: nombre, cliente_telefono: _campo("cit-telefono").value,
                cotizacion_token: _cotizacionCita,
            });
        }
    } catch (e) {
        if (!mismaSesion()) return;
        if (cita) {
            if (e.incierto) cambios.set(cita.id, { verificar: true, vista });
            else cambios.delete(cita.id);
        }
        mostrarToast(`${e.incierto ? "No se confirmó el cambio en" : "Error al guardar"} la cita de ${cliente}. ${e.message}`, true);
        cargarAgenda({ trasCambio: true });
        if (!mismaVentana()) return;
        if (e.incierto) {
            _porVerificarCita = { fecha, hora, cita, prestador, servicio, cliente };
            return verificarGuardadoCita();
        }
        boton.textContent = "Guardar";
        if (peticion === _horasCitaReq && !cita && _cotizacionCita && /cotizaci[oó]n|vuelve a cotizar/i.test(e.message)) {
            await cargarHorasCita();
            if (!mismaSesion() || !mismaVentana()) return;
            if (peticion + 1 === _horasCitaReq && _cotizacionCita) {
                msg.textContent = `Total actualizado a ${_campo("cit-total").textContent}. ` +
                    (msg.textContent || "Vuelve a elegir la hora y confirma.");
            }
        } else {
            msg.textContent = e.message;
        }
        boton.disabled = false;
        return;
    }

    if (!mismaSesion()) return;
    if (cita) cambios.delete(cita.id);
    const sinCambios = resultado?.sin_cambios;
    const guardada = cita && resultado?.horario ? { ...cita, ...resultado.horario } : resultado?.cita;
    mostrarToast(`${sinCambios ? "Cita sin cambios" : cita ? "Cita movida" : "Cita agendada"} · ${cliente}`);
    const original = mismaVentana();
    if (original) {
        cerrarModal("modal-cita");
        if (fecha !== _campo("agenda-fecha").value) sesionCachePanel.fechaManual = fecha !== hoyMX();
        _campo("agenda-fecha").value = fecha;
    }
    cargarAgenda({ guardada, trasCambio: true, actualizarHoras: !sinCambios });
    if (original && !sinCambios && cita && (cita.fecha !== fecha || cita.hora_inicio !== hora)) {
        ofrecerAvisoCliente("movida", cita, { fecha, hora });
    }
}