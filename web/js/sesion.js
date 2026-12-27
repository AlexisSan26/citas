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

// Solo un rechazo explícito, anterior a la escritura, permite presentar esta confirmación.
function confirmarRetiro(ruta, cuerpo, aviso, sesion) {
    if (!sesion || credencialActual() !== sesion) throw new Error("Sesión expirada");
    const lista = aviso.citas.join("\n");
    const mensaje = `Hay ${aviso.cantidad} citas afectadas. Seguirán agendadas y se podrán mover mientras el profesional esté activo.\n${lista}\n¿Guardar el cambio?`;
    if (!confirm(mensaje)) throw new Error("Cambio cancelado. Se conservó el catálogo.");
    return api(ruta, "PUT", { ...cuerpo, confirmar_afectadas: aviso.firma });
}
