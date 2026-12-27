(() => {
    const formulario = document.getElementById("recuperar");
    const mensaje = document.getElementById("mensaje");
    const boton = formulario.querySelector("button");
    let token = new URLSearchParams(location.hash.slice(1)).get("token");
    history.replaceState(null, "", location.pathname);
    if (token) {
        document.getElementById("solicitud").disabled = document.getElementById("solicitud").hidden = true;
        document.getElementById("cambio").disabled = document.getElementById("cambio").hidden = false;
        boton.textContent = "Guardar contraseña";
    }
    formulario.addEventListener("submit", async evento => {
        evento.preventDefault();
        if (boton.disabled) return;
        const password = document.getElementById("nueva").value;
        if (token && password !== document.getElementById("repetir").value) {
            mensaje.textContent = "Las contraseñas no coinciden.";
            return;
        }
        boton.disabled = true;
        try {
            const r = token ? await api("/auth/restablecer", "POST", { token, password })
                : await api("/auth/recuperar", "POST", { email: document.getElementById("correo").value.trim() });
            mensaje.textContent = r.mensaje;
            formulario.hidden = true;
        } catch (e) {
            mensaje.textContent = e.message;
            if (e.status !== 410) { boton.disabled = false; return; }
            document.getElementById("otra").hidden = false;
            formulario.hidden = true;
        }
        formulario.reset();
        token = null;
    });
})();
