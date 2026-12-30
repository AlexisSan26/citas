// Página pública de citas, parte 2: el paso 5 (datos del cliente), agendar y la pantalla de «cita confirmada».
// Usa las utilidades y el estado de cita.js (por eso se carga después).

const _mayuscula = t => t.charAt(0).toUpperCase() + t.slice(1);

// Filas del resumen de una cita (también la usa cita-mi-cita.js).
function htmlResumen(c) {
    const filas = [
        ["Servicio", c.servicio],
        ...(c.extras || []).map(e => [`Extra: ${e.nombre}`, _dinero(e.precio)]),
        ["Con", c.prestador],
        ...(c.zona_horaria ? [["Zona", ZONAS_MX[c.zona_horaria]]] : []),
        ...(c.revisar_zona ? [["Aviso", "Confirma la hora con el negocio por el cambio de horario."]] : []),
        ["Día", _mayuscula(fechaLarga(c.fecha))],
        ["Hora", c.hora_fin ? `${hora12(c.hora_inicio)} – ${hora12(c.hora_fin)}` : hora12(c.hora_inicio)],
        ...(c.duracion_min ? [["Duración", `${c.duracion_min} minutos`]] : []),
        ["Precio", _dinero(c.precio)],
    ];
    if (c.cliente_nombre) filas.push(["A nombre de", c.cliente_nombre]);
    return filas.map(([etiqueta, valor]) => `<div><span>${esc(etiqueta)}</span><span>${esc(valor)}</span></div>`).join("");
}

// ───────── Paso 5: datos ─────────
function prepararDatos() {
    const servicio = servicioElegido();
    const raiz = _negocio.servicios.find(s => s.id === _sel.servicioRaiz);
    const extras = _sel.extrasCotizados ?? (raiz?.extras || []).filter(e => _sel.extrasIds.includes(e.id));
    const prestador = _negocio.prestadores.find(p => p.id === _sel.prestador);
    $("resumen").innerHTML = htmlResumen({
        zona_horaria: _negocio.zona_horaria,
        servicio: _sel.servicioCotizado ?? servicio.nombre, extras,
        prestador: _sel.prestadorCotizado ?? prestador.nombre, fecha: _sel.fecha,
        hora_inicio: _sel.hora, precio: _sel.precioTotal ?? servicio.precio,
        duracion_min: _sel.duracionTotal ?? servicio.duracion_min,
    });
    $("msg-error").textContent = "";
    _revelar("paso-datos");
}

function _telefonoValido(texto) {   // devuelve los 10 dígitos o null
    let d = texto.replace(/\D/g, "");
    if (d.length === 12 && d.startsWith("52")) d = d.slice(2);
    return d.length === 10 ? d : null;
}

// Lleva el campo inválido al área visible antes de abrir el teclado móvil.
function _campoInvalido(idCampo, mensaje) {
    const campo = $(idCampo), ayuda = $(`${idCampo}-error`);
    $("msg-error").textContent = "";
    if (ayuda) ayuda.textContent = mensaje;
    campo.setAttribute("aria-invalid", "true");
    campo.focus({ preventScroll: true });
    campo.scrollIntoView({ behavior: "instant", block: "nearest" });
}

// El identificador da acceso al comprobante. Solo vive en esta pestaña y viaja en el cuerpo.
let _intentoEnMemoria = null;
const _avisoPendiente = "No pudimos comprobar tu reserva. Reintenta cuando tengas conexión o contacta al negocio antes de agendar otra.";

function _guardarIntento(intento) {
    _intentoEnMemoria = intento;
    try {
        const clave = "reserva:" + _slug;
        if (intento) sessionStorage.setItem(clave, JSON.stringify(intento));
        else sessionStorage.removeItem(clave);
    } catch { /* si se deshabilitó el almacenamiento queda la copia en memoria */ }
}

function _pendiente() {
    try { return _intentoEnMemoria || JSON.parse(sessionStorage.getItem("reserva:" + _slug)); }
    catch { return _intentoEnMemoria; }
}

function _avisoIntento(mensaje, reintentar) {
    $("mensaje-intento").textContent = mensaje;
    $("btn-recuperar").classList.toggle("oculto", !reintentar);
    $("aviso-intento").classList.toggle("oculto", !mensaje);
}

// Una prueba nueva por envío, nunca se guarda en sessionStorage ni forma parte del intento.
async function enviarReserva(solicitud) {
    const clave = _negocio?.turnstile_site_key;
    if (!clave) return apiPublica(`/publico/${_slug}/agendar`, "POST", solicitud);
    const zonaConfirmacion = $("verificacion-confirmar");
    const zona = zonaConfirmacion && !zonaConfirmacion.closest(".oculto") ? zonaConfirmacion : $("verificacion");
    const error = Object.assign(new Error("No pudimos verificar la reserva. Vuelve a intentarlo."), { codigo: "VERIFICACION" });
    let widget, script, temporizador;
    try {
        zona.textContent = "Verificando…";
        zona.scrollIntoView({block: "center"});
        const turnstile = await new Promise((resolve, reject) => {
            const fallo = () => reject(error);
            function iniciar() {
                try {
                    zona.textContent = "";
                    widget = window.turnstile.render(zona, {
                        sitekey: clave, action: "reservar", size: "compact", callback: resolve,
                        "error-callback": fallo, "expired-callback": fallo, "timeout-callback": fallo,
                    });
                } catch { fallo(); }
            }
            temporizador = setTimeout(fallo, 90000);
            if (window.turnstile) return iniciar();
            script = document.createElement("script");
            script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
            script.onload = iniciar;
            script.onerror = fallo;
            document.head.append(script);
        });
        return apiPublica(`/publico/${_slug}/agendar`, "POST", { ...solicitud, turnstile });
    } finally {
        clearTimeout(temporizador);
        if (script) {
            script.onload = script.onerror = null;
            if (!window.turnstile) script.remove();
        }
        if (widget != null) window.turnstile.remove(widget);
        zona.textContent = "";
    }
}

async function recuperarReserva(intento) {
    const vencido = () => !Number.isFinite(intento.vence) || Date.now() >= intento.vence;
    const sinDatos = () => Object.assign(new Error("Consulta tu reserva con el negocio."), { status: 410 });
    if (vencido()) throw sinDatos();
    try {
        return await apiPublica(`/publico/${_slug}/consultar-intento`, "POST", { intento_id: intento.id });
    } catch (e) {
        if (e.status !== 404) throw e;
        // Las pestañas de la versión anterior solo guardaron el identificador.
        if (vencido() || !intento.id || intento.solicitud?.intento_id !== intento.id) throw sinDatos();
        return enviarReserva(intento.solicitud);
    }
}

function _resultadoIncierto(e) {
    return !e.status || e.status === 408 || e.status >= 500;
}

async function _tramitarReserva(intento, nuevo = false) {
    const boton = $("btn-confirmar");
    if (boton.disabled) return;
    boton.disabled = $("btn-recuperar").disabled = true;
    boton.textContent = nuevo ? "Agendando…" : "Comprobando…";
    const peticion = _horasReq;
    const error = $("msg-error");
    error.textContent = "";
    _avisoIntento("", false);
    try {
        let cita;
        if (nuevo) {
            _guardarIntento(intento);
            try {
                cita = await enviarReserva(intento.solicitud);
            } catch (e) {
                if (e.segundos || e.codigo === "VERIFICACION" || !_resultadoIncierto(e)) throw e;
            }
        }
        // Una consulta como máximo por acción, incluso si se pierde el reenvío.
        if (!cita?.token) cita = await recuperarReserva(intento);
        if (!cita?.token) throw new Error(_avisoPendiente);
        mostrarListo(cita);
        _guardarIntento(null);
    } catch (e) {
        if (e.codigo === "VERIFICACION") {
            error.textContent = e.segundos ? e.message : "No pudimos verificar la reserva. Reintenta la verificación.";
            _avisoIntento(error.textContent, true);
            return;
        }
        if (_resultadoIncierto(e) || e.status === 429) {
            error.textContent = e.status === 429 ? e.message : (e.segundos || e.demora ? e.message + " " : "") + _avisoPendiente;
            _avisoIntento(error.textContent, true);
            return;
        }
        _guardarIntento(null);
        const ocupada = e.codigo === "HORA_OCUPADA" || (!e.codigo && e.message.startsWith("Esa hora ya no está disponible"));
        const recotizar = !e.codigo && /cotizaci[oó]n|vuelve a cotizar/i.test(e.message);
        const mismaSeleccion = peticion === _horasReq && _sel.hora && _sel.hora === intento.solicitud?.hora
            && _sel.fecha === intento.solicitud.fecha && _sel.cotizacionToken === intento.solicitud.cotizacion_token;
        if (mismaSeleccion && ocupada) await _horaOcupada(e.message);
        else if (mismaSeleccion && recotizar) await renovarCotizacionPublica();
        else {
            error.textContent = e.status === 410 ? "El intento venció. Verifica tu cita con el negocio antes de reservar otra."
                : recotizar ? "La cotización ya no está vigente. Vuelve a elegir el servicio."
                : _mensajeErrorReserva(e);
            if (!mismaSeleccion) _avisoIntento(error.textContent, false);
        }
    } finally {
        boton.disabled = $("btn-recuperar").disabled = false;
        boton.textContent = _pendiente() ? "Reintentar reserva" : "Confirmar cita";
    }
}

async function confirmar() {
    if ($("btn-confirmar").disabled) return;
    const pendiente = _pendiente();
    if (pendiente) return _tramitarReserva(pendiente);
    const nombre = $("cli-nombre").value.trim().replace(/\s+/g, " ");
    const telefono = _telefonoValido($("cli-telefono").value);
    const error = $("msg-error");
    error.textContent = "";
    $("cli-nombre").removeAttribute("aria-invalid");
    $("cli-telefono").removeAttribute("aria-invalid");
    if ($("cli-nombre-error")) $("cli-nombre-error").textContent = "";
    if ($("cli-telefono-error")) $("cli-telefono-error").textContent = "";

    if (!_sel.hora) { error.textContent = "Elige primero la hora de tu cita."; return; }
    if (nombre.length < 2) { _campoInvalido("cli-nombre", "Escribe tu nombre."); return; }
    if (!telefono) { _campoInvalido("cli-telefono", "Escribe tu WhatsApp con 10 dígitos."); return; }

    const bytes = crypto.getRandomValues(new Uint8Array(32));
    const id = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
    const solicitud = {
        intento_id: id, prestador_id: _sel.prestador, servicio_id: _sel.servicio,
        cotizacion_token: _sel.cotizacionToken,
        fecha: _sel.fecha, hora: _sel.hora,
        cliente_nombre: nombre, cliente_telefono: telefono,
        campo_extra: $("cli-extra").value,
    };
    return _tramitarReserva({ id, solicitud, vence: Date.now() + 30 * 60 * 1000 }, true);
}

function _mensajeErrorReserva(e) {
    const m = e && e.message ? e.message : "";
    if (e?.status === 429) return m;
    const mensajes = {
        SERVICIO_NO_DISPONIBLE: "Ese servicio ya no está disponible con la persona seleccionada. Elige otro servicio o profesional.",
        EXTRAS_NO_DISPONIBLES: "Uno o más extras ya no están disponibles. Revisa tu selección.",
        CONTACTAR_NEGOCIO: "No se pudo confirmar la reserva con este número. Comunícate con el negocio.",
        LIMITE_CITAS: "Ya tienes el máximo de citas próximas permitido. Cancela una desde «Mis citas» para reservar otra.",
        HORA_OCUPADA: "Ese horario acaba de ocuparse. Elige otra hora disponible.",
    };
    if (Object.hasOwn(mensajes, e?.codigo)) return mensajes[e.codigo];
    // Compatibilidad durante el despliegue si la API aún no envía el código.
    if (/sin conexi[oó]n|fetch|network/i.test(m)) return "No pudimos conectar con el servidor. Revisa tu internet e inténtalo de nuevo.";
    if (/429|demasiados intentos|límite diario/i.test(m)) return "Demasiados intentos. Inténtalo más tarde o contacta al negocio.";
    if (/servicio (ya )?no está disponible/i.test(m)) return mensajes.SERVICIO_NO_DISPONIBLE;
    if (/extras ya no están disponibles/i.test(m)) return mensajes.EXTRAS_NO_DISPONIBLES;
    if (/bloqueado|no puede agendar|no se pudo agendar con este número/i.test(m)) return mensajes.CONTACTAR_NEGOCIO;
    if (/ya tienes \d+ citas próximas|máximo de citas/i.test(m)) return mensajes.LIMITE_CITAS;
    if (/hora(?:rio)? (ya )?no está disponible|hora(?:rio)? ocupad/i.test(m)) return mensajes.HORA_OCUPADA;
    if (e?.status >= 500 || /500|error interno/i.test(m)) return "El servicio tiene problemas por el momento. Inténtalo más tarde.";
    return "No pudimos confirmar tu cita. Revisa tus datos o contacta al negocio.";
}

// Al corregir un campo, limpia su aviso sin esperar otro intento de envío.
document.querySelectorAll("#cli-nombre, #cli-telefono").forEach(campo => {
    campo.addEventListener("input", () => {
        campo.removeAttribute("aria-invalid");
        const ayuda = document.getElementById(`${campo.id}-error`);
        if (ayuda) ayuda.textContent = "";
    });
});

// Alguien tomó la hora mientras el cliente llenaba sus datos: se recargan las horas y elige otra.
async function _horaOcupada(mensaje) {
    const peticion = ++_horasReq;
    _sel.hora = null;
    _ocultarPasos("paso-datos");
    actualizarResumenReserva("hora");
    let horas = [];
    try { horas = await _traerHoras(_sel.fecha); } catch (e) { /* se muestra la lista vacía */ }
    if (peticion !== _horasReq) return;
    $("lista-horas").innerHTML = `<p class="error error-horas">${esc(mensaje)}</p>` + _htmlHoras(horas, "elegirHora");
    $("paso-hora").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ───────── Cita confirmada ─────────
function mostrarListo(cita) {
    guardarMiCita(_slug, cita.token);
    $("listo-resumen").innerHTML = htmlResumen(cita);

    // El enlace para ver, cambiar o cancelar la cita: la misma página con el token.
    const miEnlace = enlaceMiCita(_slug, cita.token);

    const boton = $("btn-whatsapp");
    if (cita.whatsapp_negocio) {
        const texto = `Hola, soy ${cita.cliente_nombre}. Agendé ${cita.servicio} el ${fechaLarga(cita.fecha)} a las ${hora12(cita.hora_inicio)} con ${cita.prestador}.`;
        boton.textContent = `Avisar al negocio por WhatsApp (+${cita.whatsapp_negocio})`;
        boton.href = `https://wa.me/${cita.whatsapp_negocio}?text=${encodeURIComponent(texto)}`;
        boton.classList.remove("oculto");
    } else {
        boton.classList.add("oculto");
    }

    $("listo-enlace").href = miEnlace;
    $("btn-copiar").textContent = "Copiar enlace";
    mostrarVista("vista-listo");
}

function agendarOtra() {
    volverAServicios();
    $("msg-error").textContent = "";
    mostrarVista("vista-agendar");
}

$("cli-telefono").addEventListener("keydown", e => { if (e.key === "Enter") confirmar(); });



async function copiarMiEnlace() {
    const url = $("listo-enlace").href;
    const vigente = contextoDialogo(() => $("listo-enlace").href);
    try {
        await navigator.clipboard.writeText(url);
        if (vigente()) $("btn-copiar").textContent = "¡Enlace copiado!";
    } catch (e) {
        if (vigente()) await pedirDecision({ titulo: "Copiar enlace", mensaje: "Guarda este enlace para consultar tu cita.",
            enlace: url, origen: $("btn-copiar"), vigente });
    }
}