// Página pública de citas, parte 3: «Mi cita». Se abre con el enlace #t=<token> que recibe el cliente.
// Desde aquí puede ver su cita, cancelarla o cambiar el día y la hora.
// Usa las utilidades de cita.js y htmlResumen() de cita-confirmar.js (por eso se carga al final).

let _token = null;
let _cita = null;
const _rep = { fecha: null, hora: null };
let _repReq = 0;   // descarta respuestas viejas si el cliente cambia de día rápido

const ESTADOS = { activa: "Cita confirmada", cancelada: "Cita cancelada", no_llego: "No asististe", completada: "Cita completada" };

async function iniciarMiCita(token) {
    _token = token;
    try {
        _cita = await apiPublica(`/cita/${token}`);
    } catch (e) {
        mostrarError(e.message === "Cita no encontrada"
            ? "Este enlace ya no está disponible. Si tienes una cita próxima, pide otro al negocio."
            : e.message, e.message !== "Cita no encontrada");
        return;
    }
    _slug = _cita.slug;
    guardarMiCita(_slug, token);   // si abrió el enlace de WhatsApp en este teléfono, también queda en «Mis citas»
    if (_cita.permite_reprogramar !== false) {
        try {
            _negocio = await apiPublica(`/publico/${_slug}`);
            aplicarApariencia(_negocio);
        } catch (e) { /* La cita se muestra igual sin apariencia. */ }
    }
    _pintarMiCita();
    mostrarVista("vista-cita");
}

function _yaEmpezo(c) {   // la hora de la cita ya pasó (hora de México)
    const ahora = new Date().toLocaleString("sv-SE", { timeZone: zonaReloj(c.zona_horaria) });   // AAAA-MM-DD HH:MM:SS
    return `${c.fecha} ${c.hora_inicio}` <= ahora.slice(0, 16);
}

function _mensajeCita(texto, esError = false) {
    const el = $("cita-msg");
    el.textContent = texto;
    el.className = esError ? "error" : "suave";
}

function _pintarMiCita() {
    const c = _cita;
    $("cita-estado").textContent = ESTADOS[c.estado] || c.estado;
    $("cita-estado").className = `chip chip-${c.estado}`;
    $("cita-resumen").innerHTML = c.estado === "activa" ? htmlResumen(c) : "";

    const modificable = c.estado === "activa" && !_yaEmpezo(c);
    $("cita-acciones").classList.toggle("oculto", !modificable);
    const sinReservas = c.permite_reprogramar === false;
    document.querySelector('#cita-acciones [data-accion="abrir-reprogramar"]').classList.toggle("oculto", sinReservas);
    if (!modificable || sinReservas) $("bloque-reprogramar").classList.add("oculto");

    if (c.estado === "cancelada") {
        _mensajeCita("Esta cita fue cancelada y su hora quedó libre.");
    } else if (c.estado === "activa" && !modificable) {
        _mensajeCita("Esta cita ya pasó, por eso ya no se puede cambiar.");
    } else if (modificable && sinReservas) {
        _mensajeCita("Para cambiar la hora, comunícate con el negocio. Puedes cancelar aquí.");
    } else if (c.estado !== "activa") {
        _mensajeCita("");
    }

    // Si la cita ya no sirve, se ofrece agendar una nueva
    if (!modificable && !sinReservas) {
        const nueva = urlDeNegocio(c.slug);
        if (!$("cita-nueva")) {
            $("cita-msg").insertAdjacentHTML("afterend",
                `<a id="cita-nueva" class="boton" href="${esc(nueva)}">Agendar una nueva cita</a>`);
        }
    } else if ($("cita-nueva")) {
        $("cita-nueva").remove();
    }
}

// ───────── Cancelar ─────────
async function cancelarMiCita(boton = document.querySelector('[data-accion="cancelar-cita"]')) {
    if (!_cita || _cita.estado !== "activa" || _yaEmpezo(_cita)) return;
    const token = _token;
    const slug = _slug;
    const vigente = contextoDialogo(() => [_token, _slug, _cita]);
    if (!await pedirDecision({ origen: boton, titulo: "¿Cancelar tu cita?", accion: "Cancelar cita", peligro: true, vigente,
        mensaje: datosCitaDialogo(_cita) + "\nEsta hora quedará libre para otros clientes." })
        || !vigente() || _yaEmpezo(_cita)) return;
    return guardarUnaVez(boton, async () => {
        try {
            await apiPublica(`/cita/${token}/cancelar`, "POST");
            _quitarMiCita(slug, token);
            if (_token !== token || _slug !== slug) return;
            actualizarBotonMisCitas();
            if ($("vista-mis-citas").classList.contains("activa")) abrirMisCitas();
            _cita = { estado: "cancelada", slug: _slug, permite_reprogramar: _cita.permite_reprogramar };
            _pintarMiCita();
            if (_cita.permite_reprogramar !== false) _mensajeCita("Tu cita fue cancelada. Si quieres, puedes agendar otra.");
        } catch (e) {
            if (_token === token && _slug === slug) _mensajeCita(e.message, true);
        }
    });
}

// ───────── Cambiar la hora ─────────
function abrirReprogramar() {
    _rep.fecha = _rep.hora = null;
    $("rep-error").textContent = "";
    $("rep-lista-horas").innerHTML = '<p class="sin-horas">Elige un día para ver las horas libres.</p>';
    _pintarDias("rep-tira-dias", "elegirDiaRep");
    const bloque = $("bloque-reprogramar");
    bloque.classList.remove("oculto");
    actualizarFlechasFechas("rep-tira-dias");
    bloque.querySelector("h2[tabindex]")?.focus({ preventScroll: true });
    bloque.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
                           block: "start" });
}

async function elegirDiaRep(fecha, boton) {
    _marcar("rep-tira-dias", boton);
    _rep.fecha = fecha;
    _rep.hora = null;
    $("rep-error").textContent = "";
    const peticion = ++_repReq;
    $("rep-lista-horas").innerHTML = '<p class="sin-horas">Buscando horas libres…</p>';
    try {
        const r = await apiPublica(`/cita/${_token}/horas_libres?fecha=${fecha}`);
        if (peticion !== _repReq) return;
        $("rep-lista-horas").innerHTML = _htmlHoras(r, "elegirHoraRep");
    } catch (e) {
        if (peticion !== _repReq) return;
        $("rep-lista-horas").innerHTML = `<p class="sin-horas">${esc(e.message)}</p>`;
    }
}

function elegirHoraRep(hhmm, boton) {
    _marcar("rep-lista-horas", boton);
    _rep.hora = hhmm;
    $("rep-error").textContent = "";
}

async function confirmarReprogramar() {
    const error = $("rep-error");
    error.textContent = "";
    if (!_rep.fecha || !_rep.hora) { error.textContent = "Elige el nuevo día y la nueva hora."; return; }

    const boton = $("btn-reprogramar");
    boton.disabled = true;
    boton.textContent = "Guardando…";
    try {
        _cita = await apiPublica(`/cita/${_token}/reprogramar`, "POST", { fecha: _rep.fecha, hora: _rep.hora, version_esperada: _cita.version });
        $("bloque-reprogramar").classList.add("oculto");
        _pintarMiCita();
        _mensajeCita(_cita.sin_cambios ? "Tu cita conserva la misma fecha y hora." : "Listo, cambiamos tu cita. Te esperamos.");
        window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
        error.textContent = e.message;
        if (e.codigo === "HORA_OCUPADA" || (!e.codigo && e.message.startsWith("Esa hora ya no está disponible"))) {   // alguien la tomó: se recargan las horas de ese día
            _rep.hora = null;
            try {
                const r = await apiPublica(`/cita/${_token}/horas_libres?fecha=${_rep.fecha}`);
                $("rep-lista-horas").innerHTML = _htmlHoras(r, "elegirHoraRep");
            } catch (e2) { /* la lista queda como estaba */ }
        }
    } finally {
        boton.disabled = false;
        boton.textContent = "Confirmar el cambio";
    }
}