// Un único envío. El plazo incluye leer el cuerpo y nunca implica que una escritura se deshizo.
const esperasServidor = new Map();

function segundosDeEspera(valor) {
    if (!valor) return 0;
    if (/^\d+$/.test(valor)) return Number.isSafeInteger(Number(valor)) ? Number(valor) : 0;
    const fecha = Date.parse(valor);
    return Number.isFinite(fecha) ? Math.max(0, Math.ceil((fecha - Date.now()) / 1000)) : 0;
}

function errorServicio(status, codigo, segundos, escritura) {
    const aviso = status === 429
        ? (codigo === "LIMITE_DIARIO" ? "Alcanzaste el límite diario de intentos." : "Demasiados intentos.")
        : "Servicio temporalmente no disponible.";
    const espera = segundos ? `Espera ${segundos} ${segundos === 1 ? "segundo" : "segundos"}.` : "Inténtalo más tarde.";
    const incierto = escritura && status !== 429 && codigo !== "VERIFICACION";
    const texto = incierto ? "Comprueba el resultado antes de repetir la operación." : "";
    return Object.assign(new Error([aviso, espera, texto].filter(Boolean).join(" ")),
        { status, codigo, segundos, incierto });
}

async function peticionJSON(ruta, opciones, enviar = fetch, cuenta = "") {
    const metodo = opciones.method || "GET";
    const escritura = metodo !== "GET" && !["/login", "/auth/google"].includes(ruta)
        && !/\/(consultar-intento|cotizar)$/.test(ruta);
    const clave = metodo + " " + ruta + " " + cuenta.toLowerCase();
    const pausa = esperasServidor.get(clave);
    if (pausa) {
        const segundos = Math.ceil((pausa.hasta - Date.now()) / 1000);
        if (segundos > 0) throw errorServicio(pausa.status, pausa.codigo, segundos, escritura);
        esperasServidor.delete(clave);
    }
    const control = new AbortController();
    const plazo = setTimeout(() => control.abort(), 20000);
    try {
        const res = await enviar(`${API_URL}${ruta}`, { ...opciones, signal: control.signal });
        const status = res.status;
        if (status === 429 || status >= 500 || status === 408) {
            const codigo = res.headers?.get("X-Codigo-Reserva");
            const segundos = segundosDeEspera(res.headers?.get("Retry-After"));
            if (segundos) {
                for (const [k, v] of esperasServidor) if (v.hasta <= Date.now()) esperasServidor.delete(k);
                esperasServidor.set(clave, { status, codigo, hasta: Date.now() + segundos * 1000 });
            }
            throw errorServicio(status, codigo, segundos, escritura);
        }
        let datos;
        try { datos = await res.json(); }
        catch (e) {
            if (res.ok || control.signal.aborted) throw e;
            datos = {};
        }
        if (status === 402) throw Object.assign(new Error(datos.detail || "El plan del negocio venció."), { status });
        return { res, datos };
    } catch (e) {
        if (e.status) throw e;
        const causa = control.signal.aborted ? "El servidor tardó demasiado en responder."
            : e.name === "SyntaxError" ? "Respuesta incompleta del servidor." : "Sin conexión con el servidor. Revisa tu internet.";
        const mensaje = escritura ? causa + " Comprueba el resultado antes de repetir la operación." : causa;
        throw Object.assign(new Error(mensaje), { incierto: escritura, demora: control.signal.aborted });
    } finally {
        clearTimeout(plazo);
    }
}
