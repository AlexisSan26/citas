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
    try { localStorage.setItem(`mis_citas_${slug}`, JSON.stringify(tokens)); }
    catch (e) { /* navegador sin almacenamiento: la página funciona igual, solo sin «Mis citas» */ }
}

function guardarMiCita(slug, token) {
    _escribirCitas(slug, [token, ..._leerCitas(slug).filter(t => t !== token)].slice(0, MAX_CITAS_GUARDADAS));
    actualizarBotonMisCitas();
}

function _quitarMiCita(slug, token) {
    _escribirCitas(slug, _leerCitas(slug).filter(t => t !== token));
}

// El botón solo aparece si hay algo que mostrar.
function actualizarBotonMisCitas() {
    $("btn-mis-citas").classList.toggle("oculto", !_leerCitas(_slug).length);
}

async function abrirMisCitas() {
    const lista = $("mis-citas-lista");
    lista.innerHTML = '<p class="suave">Buscando tus citas…</p>';
    mostrarVista("vista-mis-citas");

    let huboError = false;
    const citas = await Promise.all(_leerCitas(_slug).map(async token => {
        try {
            const c = await apiPublica(`/cita/${token}`);
            if (c.estado === "activa" && !_yaEmpezo(c)) return c;
            _quitarMiCita(_slug, token);   // cancelada o ya pasó: deja de guardarse
        } catch (e) {
            if (e.message === "Cita no encontrada") _quitarMiCita(_slug, token);
            else huboError = true;         // sin internet o servidor dormido: no se borra nada
        }
        return null;
    }));

    const vigentes = citas.filter(Boolean)
        .sort((a, b) => `${a.fecha} ${a.hora_inicio}`.localeCompare(`${b.fecha} ${b.hora_inicio}`));

    let html = vigentes.map(c => `
        <a class="opcion" href="${esc(enlaceMiCita(_slug, c.token))}">
            <span><strong>${esc(c.servicio)}</strong>
                <small>${esc(_mayuscula(fechaLarga(c.fecha)))} · ${hora12(c.hora_inicio)} · con ${esc(c.prestador)}</small></span>
            <span aria-hidden="true">›</span>
        </a>`).join("");
    if (huboError) html += '<p class="error">No pudimos cargar todas tus citas. Revisa tu internet e inténtalo de nuevo.</p>';
    lista.innerHTML = html || '<p class="suave">No tienes citas próximas.</p>';
    actualizarBotonMisCitas();
}

function volverAAgendar() {
    mostrarVista("vista-agendar");
}