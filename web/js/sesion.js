function credencialActual() {
    return typeof tokenAdmin === "undefined" ? localStorage.getItem(TOKEN_KEY) : tokenAdmin;
}

// Usar la credencial capturada al salir, incluso si ya se inició otra sesión.
async function revocarSesion(token, enviar, bajaPush) {
    if (!token) return;
    try {
        if (bajaPush) await Promise.race([bajaPush, new Promise(resolve => setTimeout(resolve, 1500))]);
        const respuesta = await enviar(`${API_URL}/yo/salir`, {
            method: "POST", keepalive: true, headers: { Authorization: `Bearer ${token}` }
        });
        if (!respuesta.ok && respuesta.status !== 401) throw new Error();
    } catch {
        if (!credencialActual()) {
            document.getElementById("login-msg").textContent =
                "Saliste de este dispositivo. No se pudo confirmar el cierre en el servidor.";
        }
    }
}

function valoresEditor(editor) {
    return [...editor.querySelectorAll("input, select, textarea")].map(el => [el.value, el.checked]);
}

// Capturar antes del primer PUT. Un 409 puede llegar cuando ya se edita otro registro.
function contextoRetiro(ruta) {
    if (typeof tokenAdmin !== "undefined") {
        return contextoDialogo(() => [_catNegocio?.id, _srvId, _preId, $("cat-sec-equipo").className,
            valoresEditor($("modal-catalogo"))]);
    }
    const id = Number(ruta.split("/").at(-1));
    const lista = () => ruta.includes("/prestadores/") ? _prestadores : _servicios;
    const editor = _ventanasPanel.at(-1)?.modal;
    return contextoDialogo(() => [editor && valoresEditor(editor), lista().find(r => r.id === id)]);
}

// Solo un rechazo explícito, anterior a la escritura, permite presentar esta confirmación.
async function confirmarRetiro(ruta, cuerpo, aviso, sesion, vigente) {
    if (!sesion || credencialActual() !== sesion) throw new Error("Sesión expirada");
    const lista = aviso.citas.join("\n");
    const mensaje = `Hay ${aviso.cantidad} citas afectadas. Seguirán agendadas y se podrán mover mientras el profesional esté activo.\n${lista}\n¿Guardar el cambio?`;
    const origen = document.querySelector(".modal-fondo.abierto button:disabled[id^=btn-guardar], #modal-catalogo.abierto button[type=submit]:disabled")
        || document.activeElement;
    if (!vigente?.() || !await pedirDecision({ titulo: "Citas afectadas", mensaje, accion: "Guardar cambio", vigente, origen })
        || !vigente() || credencialActual() !== sesion) {
        throw new Error("Cambio cancelado. Se conservó el catálogo.");
    }
    return api(ruta, "PUT", { ...cuerpo, confirmar_afectadas: aviso.firma });
}
