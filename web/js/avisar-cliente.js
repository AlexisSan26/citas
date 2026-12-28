// Después de cancelar o mover una cita desde el panel: ofrece avisarle al cliente por WhatsApp (un toque).
// No es automático a propósito: del cliente solo se tiene su WhatsApp, así que el mensaje sale de tu propio chat.

function _hora12Cita(hhmm) {
    return hora12(hhmm);
}

function _cuandoCita(fecha, hhmm) {
    return `${fechaLarga(fecha)} a las ${_hora12Cita(hhmm)}`;
}

// tipo: "cancelada" o "movida". cita: la cita como estaba antes. nueva: { fecha, hora } (solo si se movió).
function ofrecerAvisoCliente(tipo, cita, nueva = null) {
    const tel = String(cita.cliente_telefono || "").replace(/\D/g, "");
    if (!tel) return;   // cita anotada sin WhatsApp: no hay a quién avisar

    // La ficha ya se validó al entrar al panel. No esperar otra petición con el aviso pendiente.
    const yo = fichaPanel();
    const negocio = yo?.nombre_negocio;
    const enlace = yo?.slug && !document.body?.classList.contains("plan-vencido") ? urlDeNegocio(yo.slug) : "";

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
    document.getElementById("avi-texto").textContent = `${texto} Destino +52 ${tel}. Verifica el número antes de enviar por WhatsApp.`;
    document.getElementById("avi-enlace").href = `https://wa.me/52${tel}?text=${encodeURIComponent(mensaje)}`;
    abrirModal("modal-avisar");
}