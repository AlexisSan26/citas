// Una operación por control y registro, incluso si una lectura vuelve a pintar el botón.
const guardadosEnCurso = new Set();

async function guardarUnaVez(boton, guardar) {
    const { panelAction, adminAction, id } = boton.dataset;
    const clave = id ? `${panelAction || adminAction}:${id}` : boton;
    if (boton.disabled || guardadosEnCurso.has(clave)) return;
    const contenido = [...boton.childNodes];
    guardadosEnCurso.add(clave);
    boton.disabled = true;
    boton.textContent = "Guardando…";
    try {
        return await guardar();
    } finally {
        guardadosEnCurso.delete(clave);
        boton.replaceChildren(...contenido);
        boton.disabled = false;
    }
}
