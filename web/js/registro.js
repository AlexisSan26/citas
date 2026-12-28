// ───────── Crear mi negocio (cuenta de Google sin negocio) ─────────
function mostrarRegistro(credential) {
    const login = document.querySelector("#pantalla-login form");
    const f = document.createElement("form");
    f.className = login.className;
    f.innerHTML = `
        <h4 class="fw-bold text-center mb-1">Crea tu negocio</h4>
        <p class="text-center text-muted small">15 días de prueba gratis</p>
        <input name="nombre" class="form-control mb-2" placeholder="Nombre del negocio" maxlength="120" required>
        <label class="form-label small" for="registro-tipo">Giro del negocio</label>
        <select id="registro-tipo" name="tipo" class="form-select mb-2"><option value="barberia">Barbería</option><option value="unas">Uñas</option><option value="otro">Otro</option></select>
        <input name="whatsapp" type="tel" class="form-control mb-2" placeholder="WhatsApp (10 dígitos)" required>
        <input name="repetir_whatsapp" type="tel" autocomplete="off" class="form-control mb-2" placeholder="Repite el WhatsApp" required>
        <input name="slug" class="form-control" placeholder="Tu dirección, ej. el-filo" maxlength="60" autocapitalize="none" required>
        <div class="small text-muted text-break mb-2">citas.sancodex.com/<span data-slug></span></div>
        <input name="web" tabindex="-1" autocomplete="off" class="d-none">
        <label class="small mb-2"><input type="checkbox" name="acepta_privacidad" required> Acepto las <a href="/privacidad.html" target="_blank" rel="noopener">condiciones y el aviso de privacidad</a></label>
        <div data-msg class="small text-danger mb-2"></div>
        <button class="btn btn-dark btn-lg w-100">Crear mi negocio</button>
        <button type="button" class="btn btn-link btn-sm" data-accion="cancelar-registro">Cancelar</button>`;
    f.slug.addEventListener("input", () => { f.querySelector("[data-slug]").textContent = f.slug.value.trim().toLowerCase(); });
    f.addEventListener("submit", async e => {
        e.preventDefault();
        const msg = f.querySelector("[data-msg]");
        const boton = f.querySelector("button");
        msg.textContent = "";
        boton.disabled = true;
        try {
            const res = await originalFetch(`${API_URL}/auth/google/registro`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ credential, ...Object.fromEntries(new FormData(f)),
                    aviso_version: "2026-12-24", acepta_privacidad: f.elements.acepta_privacidad.checked })
            });
            const datos = await res.json();
            if (!res.ok) {
                msg.textContent = res.status === 429 ? "Demasiados intentos. Prueba mañana."
                    : typeof datos.detail === "string" ? datos.detail : "Revisa los datos.";
                return;
            }
            localStorage.setItem(TOKEN_KEY, datos.access_token);
            location.reload();
        } catch (err) {
            msg.textContent = "No se pudo conectar con el servidor.";
        } finally {
            boton.disabled = false;
        }
    });
    f.querySelector("[data-accion='cancelar-registro']").addEventListener("click", () => location.reload());
    login.classList.add("d-none");
    login.after(f);
}