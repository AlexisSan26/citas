// Página pública de citas, parte 2: el paso 5 (datos del cliente), agendar y la pantalla de «cita confirmada».
// Usa las utilidades y el estado de cita.js (por eso se carga después).

const _mayuscula = t => t.charAt(0).toUpperCase() + t.slice(1);

// Filas del resumen de una cita (también la usa cita-mi-cita.js).
function htmlResumen(c) {
    const filas = [
        ["Servicio", c.servicio],
        ...(c.extras || []).map(e => [`Extra: ${e.nombre}`, _dinero(e.precio)]),
        ["Con", c.prestador],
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
    const catalogo = [..._negocio.servicios, ..._negocio.servicios.flatMap(s => s.variantes || [])];
    const servicio = catalogo.find(s => s.id === _sel.servicio);
    const raiz = _negocio.servicios.find(s => s.id === _sel.servicioRaiz);
    const extras = (raiz?.extras || []).filter(e => _sel.extrasIds.includes(e.id));
    const prestador = _negocio.prestadores.find(p => p.id === _sel.prestador);
    $("resumen").innerHTML = htmlResumen({
        servicio: servicio.nombre, extras, prestador: prestador.nombre, fecha: _sel.fecha,
        hora_inicio: _sel.hora, precio: _sel.precioTotal ?? servicio.precio,
        duracion_min: _sel.duracionTotal ?? servicio.duracion_min,
    });
    const aviso = $("resumen-aviso"); if (aviso) aviso.textContent = "Revisa el servicio, la fecha y la hora antes de confirmar.";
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
    campo.scrollIntoView({ behavior: "smooth", block: "center" });
    window.setTimeout(() => campo.focus({ preventScroll: true }), 220);
}

async function confirmar() {
    const boton = $("btn-confirmar");
    if (boton.disabled) return;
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

    const peticion = _horasReq;
    boton.disabled = true;
    boton.textContent = "Agendando…";
    try {
        const cita = await apiPublica(`/publico/${_slug}/agendar`, "POST", {
            prestador_id: _sel.prestador, servicio_id: _sel.servicio,
            cotizacion_token: _sel.cotizacionToken,
            fecha: _sel.fecha, hora: _sel.hora,
            cliente_nombre: nombre, cliente_telefono: telefono,
            campo_extra: $("cli-extra").value,
        });
        mostrarListo(cita);
    } catch (e) {
        if (peticion !== _horasReq) return;
        if (e.message.startsWith("Esa hora ya no está disponible")) await _horaOcupada(e.message);
        else if (_sel.cotizacionToken && /cotizaci[oó]n|vuelve a cotizar/i.test(e.message)) {
            const botonPrestador = $("lista-prestadores").querySelector(".sel");
            if (botonPrestador) await elegirPrestador(_sel.prestador, botonPrestador);
        } else error.textContent = _mensajeErrorReserva(e);
    } finally {
        boton.disabled = false;
        boton.textContent = "Confirmar cita";
    }
}

function _mensajeErrorReserva(e) {
    const m = e && e.message ? e.message : "";
    if (/sin conexi[oó]n|fetch|network/i.test(m)) return "No pudimos conectar con el servidor. Revisa tu internet e inténtalo de nuevo.";
    if (/no est[aá] disponible|ocupad/i.test(m)) return "Ese horario acaba de ocuparse. Elige otra hora disponible.";
    if (/ya tienes \d+ citas próximas|máximo de citas/i.test(m)) return "Ya tienes el máximo de citas próximas permitido. Cancela una desde «Mis citas» para reservar otra.";
    if (/bloqueado|no puede agendar/i.test(m)) return "Este número no puede reservar con este negocio. Comunícate directamente con el negocio.";
    if (/servicio no está disponible/i.test(m)) return "Ese servicio ya no está disponible con la persona seleccionada. Elige otro servicio o profesional.";
    if (/429|demasiados intentos/i.test(m)) return "Hiciste varios intentos seguidos. Espera un minuto y vuelve a intentarlo.";
    if (/500|error interno/i.test(m)) return "El servicio tiene problemas por el momento. Inténtalo de nuevo en unos minutos.";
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
    try {
        await navigator.clipboard.writeText(url);
        $("btn-copiar").textContent = "¡Enlace copiado!";
    } catch (e) {
        prompt("Copia tu enlace:", url);
    }
}