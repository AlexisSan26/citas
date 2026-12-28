// «Mis citas»: este teléfono recuerda los enlaces de las citas que se agendaron o abrieron aquí.
// No se busca por número de teléfono a propósito: cualquiera que lo supiera podría ver o cancelar tu cita.

const MAX_CITAS_GUARDADAS = 10;

function _leerCitas(slug) {
    try {
        const lista = JSON.parse(localStorage.getItem(`mis_citas_${slug}`));
        return Array.isArray(lista) ? lista.filter(tokenCitaValido).slice(0, MAX_CITAS_GUARDADAS) : [];
    } catch (e) { return []; }
}

function _escribirCitas(slug, tokens) {
    try { localStorage.setItem(`mis_citas_${slug}`, JSON.stringify(tokens.slice(0, MAX_CITAS_GUARDADAS))); }
    catch (e) { /* navegador sin almacenamiento: la página funciona igual, solo sin «Mis citas» */ }
}

function guardarMiCita(slug, token) {
    _escribirCitas(slug, [token, ..._leerCitas(slug).filter(t => t !== token)]);
    actualizarBotonMisCitas();
}

function _quitarMiCita(slug, token) {
    _escribirCitas(slug, _leerCitas(slug).filter(t => t !== token));
}

// La fecha se compara en la zona del negocio; se conserva toda la fecha de hoy.
function _hoyCitasMX(zona) {
    return new Date().toLocaleDateString("en-CA", { timeZone: zona ? zonaReloj(zona) : "America/Mexico_City" });
}

function _mostrarHastaFinDeDia(cita) {
    return typeof cita.fecha === "string" && /^\d{4}-\d{2}-\d{2}$/.test(cita.fecha)
        && cita.fecha >= _hoyCitasMX(cita.zona_horaria);
}

function _estadoVisibleCita(estado) {
    return ({
        activa: "Confirmada",
        cancelada: "Cancelada",
        no_llego: "No asististe",
        completada: "Cita completada",
    })[estado] || estado;
}

// El botón permanece mientras haya al menos un token; la sincronización con el servidor
// retira los vencidos sin depender de que el cliente abra «Mis citas».
function actualizarBotonMisCitas() {
    const boton = $("btn-mis-citas");
    if (boton) boton.classList.toggle("oculto", !_leerCitas(_slug).length);
}

async function sincronizarMisCitas() {
    const tokens = _leerCitas(_slug);
    if (!tokens.length) {
        actualizarBotonMisCitas();
        return [];
    }
    const citas = await Promise.all(tokens.map(async token => {
        try {
            const cita = await apiPublica(`/cita/${token}`);
            if (!_mostrarHastaFinDeDia(cita)) {
                _quitarMiCita(_slug, token);
                return null;
            }
            return cita; // GET refresca estado y fecha tras cancelaciones o reprogramaciones.
        } catch (e) {
            if (e.message === "Cita no encontrada") {
                _quitarMiCita(_slug, token);
                return null;
            }
            return { token, error: true }; // Sin red/servidor: conservar el token y no asumir que venció.
        }
    }));
    actualizarBotonMisCitas();
    return citas.filter(Boolean);
}

async function abrirMisCitas() {
    const lista = $("mis-citas-lista");
    lista.innerHTML = '<p class="suave">Buscando tus citas…</p>';
    mostrarVista("vista-mis-citas");

    const citas = await sincronizarMisCitas();
    const huboError = citas.some(c => c.error);
    const visibles = citas.filter(c => !c.error)
        .sort((a, b) => `${a.fecha} ${a.hora_inicio}`.localeCompare(`${b.fecha} ${b.hora_inicio}`));

    let html = visibles.map(c => `
        <a class="opcion" href="${esc(enlaceMiCita(_slug, c.token))}">
            <span><strong>${esc(c.servicio)}</strong>
                <small>${esc(_mayuscula(fechaLarga(c.fecha)))} · ${hora12(c.hora_inicio)} · con ${esc(c.prestador)}</small>
                <small class="estado-mis-citas estado-mis-citas-${esc(c.estado)}">${esc(_estadoVisibleCita(c.estado))}</small></span>
            <span aria-hidden="true">›</span>
        </a>`).join("");
    if (huboError) html += '<p class="error">No pudimos cargar todas tus citas. Revisa tu internet e inténtalo de nuevo.</p>';
    lista.innerHTML = html || (huboError
        ? '<p class="suave">No pudimos consultar tus citas. Inténtalo de nuevo cuando tengas conexión.</p>'
        : '<p class="suave">No tienes citas de hoy o futuras.</p>');
    actualizarBotonMisCitas();
}

function volverAAgendar() {
    mostrarVista("vista-agendar");
}
