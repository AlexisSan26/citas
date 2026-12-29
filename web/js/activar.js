(() => {
    const formulario = document.getElementById("activar");
    const mensaje = document.getElementById("mensaje");
    const boton = formulario.querySelector("button");
    let invitacion = new URLSearchParams(location.hash.slice(1)).get("invitacion");
    history.replaceState(null, "", location.pathname + location.search);
    if (!/^[A-Za-z0-9_-]{43}$/.test(invitacion || "")) {
        formulario.hidden = true;
        mensaje.textContent = "Abre el enlace completo de invitación que recibiste.";
        return;
    }
    formulario.addEventListener("submit", async evento => {
        evento.preventDefault();
        if (boton.disabled) return;
        const password = document.getElementById("nueva").value;
        if (password !== document.getElementById("repetir").value) {
            mensaje.textContent = "Las contraseñas no coinciden.";
            return;
        }
        boton.disabled = true;
        try {
            await api("/auth/activar", "POST", {
                invitacion, password, acepta_privacidad: document.getElementById("acepto").checked,
                condiciones_version: "2026-12-29-borrador", confirma_condiciones: document.getElementById("condiciones-leidas").checked,
                aviso_version: "2026-12-29-borrador",
            });
            invitacion = null;
            formulario.reset();
            formulario.hidden = true;
            mensaje.textContent = "Cuenta activada. Entra con tu correo y tu nueva contraseña.";
            const entrar = document.getElementById("entrar");
            if (API_URL.startsWith("https://")) entrar.href = "/negocio";
            entrar.hidden = false;
            entrar.focus();
        } catch (e) {
            mensaje.textContent = e.message;
            boton.disabled = false;
            if (e.status === 410) {
                formulario.reset();
                formulario.hidden = true;
            }
        }
    });
})();
