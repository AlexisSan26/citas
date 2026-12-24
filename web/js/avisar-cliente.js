// Después de cancelar o mover una cita desde el panel: ofrece avisarle al cliente por WhatsApp (un toque).
// No es automático a propósito: del cliente solo se tiene su WhatsApp, así que el mensaje sale de tu propio chat.

function _hora12Cita(hhmm) {
    const [h, m] = hhmm.split(":").map(Number);
    return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
}

function _cuandoCita(fecha, hhmm) {
    return `${fechaLarga(fecha)} a las ${_hora12Cita(hhmm)}`;
}

// tipo: "cancelada" o "movida". cita: la cita como estaba antes. nueva: { fecha, hora } (solo si se movió).
async function ofrecerAvisoCliente(tipo, cita, nueva = null) {
    const tel = String(cita.cliente_telefono || "").replace(/\D/g, "");
    if (!tel) return;   // cita anotada sin WhatsApp: no hay a quién avisar

    let negocio = "", enlace = "";
    try {
        const yo = await api("/yo");
        negocio = yo.nombre_negocio;
        enlace = urlDeNegocio(yo.slug);
    } catch (e) { /* el aviso se ofrece igual, sin el nombre y el enlace */ }

    const saludo = `Hola ${cita.cliente_nombre}, te escribimos${negocio ? " de " + negocio : ""}.`;
    const antes = _cuandoCita(cita.fecha, cita.hora_inicio);
    let mensaje, texto;
    if (tipo === "cancelada") {
        mensaje = `${saludo} Tuvimos que cancelar tu cita de ${cita.servicio} del ${antes}. Disculpa las molestias.`
            + (enlace ? ` Si quieres otra hora, agenda aquí: ${enlace}` : "");
        texto = "La cita quedó cancelada.";
    } else {
        let enlaceCita = "";
        if (enlace && cita.token) {
            const url = new URL(enlace);
            url.hash = "t=" + encodeURIComponent(cita.token);
            enlaceCita = url.href;
        }
        mensaje = `${saludo} Movimos tu cita de ${cita.servicio}: era el ${antes} y ahora es el `
            + `${_cuandoCita(nueva.fecha, nueva.hora)}.`
            + (enlaceCita ? ` Si necesitas cambiar la hora o cancelar: ${enlaceCita}` : "");
        texto = "La cita quedó en la nueva hora.";
    }

    document.getElementById("avi-titulo").textContent = `¿Avisar a ${cita.cliente_nombre}?`;
    document.getElementById("avi-texto").textContent = `${texto} Se abrirá WhatsApp con el mensaje ya escrito; tú solo lo envías.`;
    document.getElementById("avi-enlace").href = `https://wa.me/52${tel}?text=${encodeURIComponent(mensaje)}`;
    abrirModal("modal-avisar");
}