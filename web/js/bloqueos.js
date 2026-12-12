// Pantalla de bloqueos: ausencias de un prestador ("el jueves salgo a las 7", vacaciones).
// Crear un bloqueo NO cancela citas: avisa cuáles quedan dentro y el dueño decide.
let _bloqueos = [];

function _ahoraMX() {   // "AAAA-MM-DDTHH:MM" en hora de México
    return new Date().toLocaleString("sv-SE", { timeZone: "America/Mexico_City" }).slice(0, 16).replace(" ", "T");
}

function _sugerirRangoBloqueo() {
    const ahora = _ahoraMX();
    const hora = parseInt(ahora.slice(11, 13), 10);
    const dia = hora >= 22 ? sumarDias(ahora.slice(0, 10), 1) : ahora.slice(0, 10);
    const h = hora >= 22 ? 9 : hora + 1;
    const hh = n => String(n).padStart(2, "0");
    document.getElementById("bloq-inicio").value = `${dia}T${hh(h)}:00`;
    document.getElementById("bloq-fin").value = `${dia}T${hh(h + 1)}:00`;
}

async function abrirBloqueos() {
    document.getElementById("bloq-aviso").innerHTML = "";
    if (!document.getElementById("bloq-inicio").value) _sugerirRangoBloqueo();
    const sel = document.getElementById("bloq-prestador");
    const elegido = sel.value;
    try {
        const prestadores = (await api("/panel/prestadores")).filter(p => p.activo);
        sel.innerHTML = prestadores.length
            ? prestadores.map(p => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("")
            : '<option value="">Primero crea un prestador</option>';
        if (elegido && prestadores.some(p => String(p.id) === elegido)) sel.value = elegido;
    } catch (e) {
        mostrarToast(e.message, true);
    }
    cargarBloqueos();
}

async function cargarBloqueos() {
    const lista = document.getElementById("bloqueos-lista");
    try {
        _bloqueos = await api("/panel/bloqueos");
        lista.innerHTML = _htmlBloqueos();
    } catch (e) {
        lista.innerHTML = `<div class="vacio">${esc(e.message)}</div>`;
    }
}

function _cuando(inicio, fin) {   // inicio y fin: "AAAA-MM-DDTHH:MM"
    const [diaIni, horaIni] = inicio.split("T");
    const [diaFin, horaFin] = fin.split("T");
    if (diaIni === diaFin) return `${fechaLarga(diaIni)} · ${horaIni} a ${horaFin}`;
    return `${fechaLarga(diaIni)} ${horaIni} → ${fechaLarga(diaFin)} ${horaFin}`;
}

function _htmlBloqueos() {
    if (!_bloqueos.length) return '<div class="vacio">No hay bloqueos activos ni próximos</div>';
    return _bloqueos.map(b => `
        <div class="tarjeta">
            <div class="tarjeta-fila">
                <div>
                    <div class="tarjeta-titulo">${esc(b.prestador)}</div>
                    <div class="tarjeta-detalle text-capitalize">${esc(_cuando(b.inicio, b.fin))}</div>
                    ${b.motivo ? `<div class="tarjeta-detalle">${esc(b.motivo)}</div>` : ""}
                </div>
            </div>
            <div class="acciones">
                <button class="btn btn-outline-danger btn-sm" onclick="quitarBloqueo(${b.id})">Quitar bloqueo</button>
            </div>
        </div>`).join("");
}

async function crearBloqueo() {
    const prestador_id = parseInt(document.getElementById("bloq-prestador").value, 10);
    const inicio = document.getElementById("bloq-inicio").value;
    const fin = document.getElementById("bloq-fin").value;
    const motivo = document.getElementById("bloq-motivo").value.trim();

    if (!prestador_id) { mostrarToast("Elige un prestador", true); return; }
    if (!inicio || !fin) { mostrarToast("Escribe desde cuándo y hasta cuándo", true); return; }
    if (fin <= inicio) { mostrarToast("El «hasta» debe ser después del «desde»", true); return; }

    try {
        const r = await api("/panel/bloqueos", "POST", { prestador_id, inicio, fin, motivo: motivo || null });
        document.getElementById("bloq-motivo").value = "";
        _mostrarConflictos(r.citas_en_conflicto);
        mostrarToast("Bloqueo creado");
        cargarBloqueos();
    } catch (e) {
        mostrarToast(e.message, true);
    }
}

function _mostrarConflictos(citas) {
    const aviso = document.getElementById("bloq-aviso");
    if (!citas.length) { aviso.innerHTML = ""; return; }
    aviso.innerHTML = `
        <div class="alert alert-warning">
            <strong>⚠️ ${citas.length === 1 ? "Hay 1 cita agendada" : `Hay ${citas.length} citas agendadas`} dentro de este bloqueo.</strong>
            No se cancelaron. Avisa al cliente o cancélalas en la Agenda:
            <ul class="mb-0 mt-2">${citas.map(c => `
                <li><span class="text-capitalize">${esc(fechaLarga(c.fecha))}</span> · ${esc(c.hora_inicio)} ·
                    ${esc(c.cliente_nombre)}
                    ${c.cliente_telefono ? `· <a href="https://wa.me/52${esc(c.cliente_telefono)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}</li>`).join("")}
            </ul>
        </div>`;
}

async function quitarBloqueo(id) {
    if (!confirm("¿Quitar este bloqueo? Esas horas volverán a estar disponibles para los clientes.")) return;
    try {
        await api(`/panel/bloqueos/${id}`, "DELETE");
        mostrarToast("Bloqueo quitado");
    } catch (e) {
        mostrarToast(e.message, true);
    }
    cargarBloqueos();
}
