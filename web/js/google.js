// ───────── Entrar con Google ─────────
const GOOGLE_CLIENT_ID = "795426240727-k4olrnvm3rht9effjr0ohtd6jkbfj091.apps.googleusercontent.com";

function iniciarGoogle() {
    google.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: entrarConGoogle });
    google.accounts.id.renderButton(document.getElementById("google-boton"),
        { theme: "outline", size: "large", text: "continue_with", locale: "es", width: Math.min(320, window.innerWidth - 80) });
}

async function entrarConGoogle(respuesta) {
    const msg = document.getElementById("google-msg");
    msg.textContent = "";
    try {
        const res = await originalFetch(`${API_URL}/auth/google`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ credential: respuesta.credential })
        });
        if (res.status === 429) { msg.textContent = "Demasiados intentos. Espera un minuto."; return; }
        if (res.status === 404) { msg.textContent = "Ese correo de Google no tiene un negocio registrado."; return; }
        if (!res.ok) { msg.textContent = "No se pudo entrar con Google."; return; }
        const datos = await res.json();
        localStorage.setItem(TOKEN_KEY, datos.access_token);
        await iniciarPanel();
    } catch (e) {
        msg.textContent = "No se pudo conectar con el servidor.";
    }
}