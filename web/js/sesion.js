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
        if (!localStorage.getItem(TOKEN_KEY)) {
            document.getElementById("login-msg").textContent =
                "Saliste de este dispositivo. No se pudo confirmar el cierre en el servidor.";
        }
    }
}
