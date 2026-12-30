// La credencial, la vista y el editor pueden cambiar mientras se espera al usuario.
function contextoDialogo(registro = () => null) {
    const panel = typeof sesionCachePanel !== "undefined";
    const admin = typeof tokenAdmin !== "undefined";
    const contexto = panel ? capturarContextoModal() : null;
    const credencial = admin ? tokenAdmin : null;
    const ventana = admin ? dialogosAdmin.at(-1) : null;
    const pantalla = document.body.dataset.pantalla;
    const vista = document.querySelector(".vista.activa");
    const firma = JSON.stringify(registro());
    return () => (!panel || (contexto.mismaSesion() && contexto.mismaVentana()))
        && (!admin || (credencial && tokenAdmin === credencial && ventana === dialogosAdmin.at(-1)))
        && pantalla === document.body.dataset.pantalla && vista === document.querySelector(".vista.activa")
        && firma === JSON.stringify(registro());
}

function datosCitaDialogo(cita) {
    return [cita.cliente_nombre, cita.fecha, cita.hora_inicio].filter(Boolean).join(" · ");
}

let cerrarDialogoActual = null;

// showModal aísla el fondo, incluso si el origen es otro modal del panel.
async function pedirDecision({ titulo, mensaje, accion, peligro = false, telefono, enlace,
    origen = document.activeElement, vigente = contextoDialogo() }) {
    if (cerrarDialogoActual || document.querySelector("dialog[open]") || !vigente()) return null;
    document.querySelector("dialog.decision:not([open])")?.remove();
    const dialogo = document.createElement("dialog");
    dialogo.className = "decision";
    dialogo.setAttribute("aria-labelledby", "decision-titulo");
    dialogo.setAttribute("aria-describedby", "decision-mensaje");
    dialogo.innerHTML = `
        <div class="decision-caja">
            <h2 id="decision-titulo"></h2>
            <p id="decision-mensaje"></p>
            <div role="status"></div>
            <div class="decision-botones">
                <button type="button">Volver</button>
                <button type="button" class="decision-accion"></button>
            </div>
        </div>`;
    dialogo.querySelector("h2").textContent = titulo;
    dialogo.querySelector("p").textContent = mensaje;
    const [volver, continuar] = dialogo.querySelectorAll("button");
    continuar.textContent = enlace ? "Copiar" : accion;
    continuar.classList.toggle("destructiva", peligro);
    const aviso = dialogo.querySelector('[role="status"]');
    let campo;
    if (enlace || telefono !== undefined) {
        campo = document.createElement("input");
        campo.type = enlace ? "text" : "tel";
        campo.readOnly = !!enlace;
        campo.autocomplete = "off";
        campo.setAttribute("aria-label", enlace ? "Enlace privado" : "WhatsApp de 10 dígitos");
        campo.value = enlace || telefono || "";
        aviso.before(campo);
    }

    const resultado = await new Promise(resolve => {
        function terminar(valor = null) {
            if (cerrarDialogoActual !== terminar) return;
            cerrarDialogoActual = null;
            dialogo.close();
            dialogo.inert = true;
            const salida = dialogo.getAnimations().map(a => a.finished);
            if (salida.length) Promise.allSettled(salida).then(() => dialogo.remove());
            else dialogo.remove();
            if (origen?.isConnected && vigente()) {
                // Al cancelar, el finally habilita el botón y puede refrescar la lista.
                if (origen.disabled) {
                    const mismaVista = contextoDialogo();
                    setTimeout(() => {
                        if (mismaVista() && !cerrarDialogoActual) origen.focus({ preventScroll: true });
                    }, 0);
                } else origen.focus({ preventScroll: true });
            }
            resolve(valor);
        }
        cerrarDialogoActual = terminar;
        volver.onclick = () => terminar();
        continuar.onclick = async () => {
            if (!vigente()) return terminar();
            if (!enlace) return terminar(campo ? campo.value : true);
            campo.select();
            try {
                await navigator.clipboard.writeText(enlace);
                terminar(true);
            } catch {
                aviso.textContent = "Mantén presionado el enlace para copiarlo.";
                if (!dialogo.open) return;
                campo.focus();
                campo.select();
            }
        };
        dialogo.onclose = () => terminar();
        dialogo.oncancel = e => { e.preventDefault(); terminar(); };
        dialogo.onclick = e => { if (e.target === dialogo) terminar(); };
        dialogo.onkeydown = e => {
            e.stopPropagation();
            if (e.key === "Escape") {
                e.preventDefault();
                terminar();
            } else if (e.key === "Enter" && e.target === campo) {
                e.preventDefault();
                continuar.click();
            } else if (e.key === "Tab") {
                const primero = campo || volver;
                if (e.shiftKey && e.target === primero || !e.shiftKey && e.target === continuar) {
                    e.preventDefault();
                    (e.shiftKey ? continuar : primero).focus();
                }
            }
        };
        document.body.append(dialogo);
        dialogo.showModal();
        (campo || volver).focus({ preventScroll: true });
        campo?.select();
    });
    return vigente() ? resultado : null;
}
