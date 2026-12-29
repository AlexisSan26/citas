// ───────── Crear mi negocio (cuenta de Google sin negocio) ─────────
function mostrarRegistro(credential) {
    const login = document.querySelector("#pantalla-login form");
    const f = document.createElement("form");
    f.className = login.className;
    f.id = "registro-negocio";
    f.innerHTML = `
        <h4 class="fw-bold text-center mb-1">Crea tu negocio</h4>
        <p class="text-center text-muted small">15 días de prueba gratis</p>
        <p class="small">Borrador · Alexis Sanchez Portilla (Sancodex), domicilio pendiente. Usamos tus datos de contacto, acceso y negocio para gestionar tu cuenta, dar soporte y prevenir abusos. <a href="/privacidad.html" target="_blank" rel="noopener noreferrer">Aviso integral y opciones para limitar su uso</a>. <a href="/cuenta/condiciones-2026-12-29-borrador.html" target="_blank" rel="noopener noreferrer">Condiciones en revisión</a>.</p>
        <label class="form-label small" for="registro-nombre">Nombre del negocio</label>
        <input id="registro-nombre" aria-describedby="registro-msg" name="nombre" class="form-control mb-2" placeholder="Nombre del negocio" maxlength="120" required>
        <label class="form-label small" for="registro-tipo">Giro del negocio</label>
        <select id="registro-tipo" aria-describedby="registro-msg" name="tipo" class="form-select mb-2"><option value="barberia">Barbería</option><option value="unas">Uñas</option><option value="otro">Otro</option></select>
        <label class="form-label small" for="registro-zona">Zona horaria del negocio</label>
        <select id="registro-zona" name="zona_horaria" aria-describedby="registro-msg" class="form-select mb-2" required></select>
        <label class="form-label small" for="registro-whatsapp">WhatsApp del negocio (10 dígitos)</label>
        <input id="registro-whatsapp" aria-describedby="registro-msg" name="whatsapp" type="tel" class="form-control mb-2" placeholder="WhatsApp (10 dígitos)" required>
        <label class="form-label small" for="registro-repetir_whatsapp">Repite el WhatsApp</label>
        <input id="registro-repetir_whatsapp" aria-describedby="registro-msg" name="repetir_whatsapp" type="tel" autocomplete="off" class="form-control mb-2" placeholder="Repite el WhatsApp" required>
        <label class="form-label small" for="registro-slug">Dirección de tu página</label>
        <input id="registro-slug" aria-describedby="registro-msg" name="slug" class="form-control" placeholder="Tu dirección, ej. el-filo" maxlength="60" autocapitalize="none" required>
        <div class="small text-muted text-break mb-2">citas.sancodex.com/<span data-slug></span></div>
        <input name="web" tabindex="-1" autocomplete="off" class="d-none">
        <label class="small mb-2"><input type="checkbox" name="acepta_privacidad" required aria-describedby="registro-msg"> He leído el <a href="/privacidad.html" target="_blank" rel="noopener">aviso de privacidad en revisión</a></label>
        <label class="small mb-2"><input type="checkbox" name="confirma_condiciones" required aria-describedby="registro-msg"> He leído las condiciones en revisión. La prueba no autoriza cobros.</label>
        <div id="registro-msg" data-msg role="alert" class="small text-danger mb-2"></div>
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
            const { res, datos } = await peticionJSON("/auth/google/registro", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ credential, ...Object.fromEntries(new FormData(f)),
                    condiciones_version: "2026-12-29-borrador", confirma_condiciones: f.elements.confirma_condiciones.checked,
                    aviso_version: "2026-12-29-borrador", acepta_privacidad: f.elements.acepta_privacidad.checked })
            }, originalFetch);
            if (!res.ok) {
                msg.textContent = typeof datos.detail === "string" ? datos.detail : "Revisa los datos.";
                return;
            }
            localStorage.setItem(TOKEN_KEY, datos.access_token);
            location.reload();
        } catch (err) {
            msg.textContent = err.message;
        } finally {
            boton.disabled = false;
        }
    });
    f.querySelector("[data-accion='cancelar-registro']").addEventListener("click", () => location.reload());
    login.classList.add("d-none");
    llenarZonas(f.elements.zona_horaria);
    login.after(f);
    f.querySelector("h4").tabIndex = -1;
    f.querySelector("h4").focus();
}