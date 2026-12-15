// Vista previa de «Apariencia»: el panel mete esta misma página en un marco (?vista_previa=1) y le manda
// los datos todavía sin guardar con postMessage. Así el dueño ve la página real, no una copia que se desfase.
// Solo se activa dentro de un marco y solo escucha al panel (mismo origen).

function iniciarVistaPrevia() {
    const p = new URLSearchParams(window.location.search);
    if (!p.has("vista_previa") || window.parent === window) return false;

    document.documentElement.classList.add("vista-previa");   // sin clics: es solo para mirar
    window.addEventListener("message", e => {
        if (e.origin !== window.location.origin || e.source !== window.parent) return;
        if (!e.data || e.data.tipo !== "vista-previa") return;
        _pintarVistaPrevia(e.data.negocio);
    });
    window.parent.postMessage({ tipo: "vista-previa-lista" }, window.location.origin);
    return true;
}

function _pintarVistaPrevia(n) {
    const hex = /^#[0-9a-f]{6}$/i;
    if (!n || !hex.test(n.color_principal) || !hex.test(n.color_fondo) || !Array.isArray(n.servicios)) return;

    // aplicarApariencia solo agrega cosas: se limpia lo que pudo quedar de la vez anterior (logo y portada quitados)
    $("logo").classList.add("oculto");
    $("logo").removeAttribute("src");
    $("portada").classList.add("oculto");
    $("portada").removeAttribute("src");
    $("cabecera").classList.remove("con-portada");

    _negocio = n;
    aplicarApariencia(n);
    _pintarServicios();
    mostrarVista("vista-agendar");
}
