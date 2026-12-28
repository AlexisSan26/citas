// Pantalla "Mi enlace": la dirección de la página de citas del negocio, para copiarla o imprimir su QR.
let _slugEnlace = null;

async function abrirEnlace(yo = fichaPanel()) {
    const campo = document.getElementById("enlace-url");
    const caja = document.getElementById("enlace-qr");
    const compartir = document.getElementById("enlace-wa");
    const borrador = typeof sesionCachePanel !== "undefined" && sesionCachePanel?.borrador === true;
    document.getElementById("enlace-borrador").hidden = !borrador;
    document.getElementById("enlace-publicado").hidden = borrador;
    _slugEnlace = borrador ? null : yo?.slug || null;
    const url = _slugEnlace ? urlDeNegocio(_slugEnlace) : "";
    if (campo.value !== url) campo.value = url;
    const descargar = document.getElementById("descargar-qr");
    if (!url) {
        descargar.disabled = true;
        caja.ariaHidden = null;
        compartir.removeAttribute("href");
        caja.textContent = "";
        delete caja.dataset.url;
        return;
    }
    compartir.href = `https://wa.me/?text=${encodeURIComponent(`Agenda tu cita en ${yo.nombre_negocio}: ${url}`)}`;
    if (caja.dataset.url === url) return;
    descargar.disabled = true;
    if (typeof QRCode === "undefined") {
        caja.ariaHidden = null;
        caja.textContent = "Preparando QR…";
        try {
            await cargarBibliotecaPanel("qr");
        } catch {
            if (campo.value === url) caja.textContent = "No se pudo generar el QR. Vuelve a abrir Mi enlace.";
            return;
        }
        if (campo.value !== url || caja.dataset.url === url) return;
    }
    caja.textContent = "";
    new QRCode(caja, { text: url, width: 600, height: 600, correctLevel: QRCode.CorrectLevel.M });
    // La dirección y la acción de copia ya están disponibles en el campo contiguo.
    const imagen = caja.querySelector("img");
    if (imagen) imagen.alt = "";
    caja.ariaHidden = "true";
    caja.dataset.url = url;
    descargar.disabled = false;
}

async function copiarEnlace() {
    const campo = document.getElementById("enlace-url");
    if (!campo.value) return;
    try {
        await navigator.clipboard.writeText(campo.value);
    } catch (e) {   // sin https (ej. probando por la IP de la red local) no hay portapapeles moderno
        campo.select();
        if (!document.execCommand("copy")) { mostrarToast("Mantén presionado el enlace para copiarlo", true); return; }
    }
    mostrarToast("Enlace copiado");
}

// Descarga el QR con margen blanco: sin ese margen muchas cámaras no lo leen.
function descargarQR() {
    const qr = document.querySelector("#enlace-qr canvas");
    if (!qr) return;
    const margen = 60;
    const lienzo = document.createElement("canvas");
    lienzo.width = lienzo.height = qr.width + margen * 2;
    const ctx = lienzo.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, lienzo.width, lienzo.height);
    ctx.drawImage(qr, margen, margen);
    const a = document.createElement("a");
    a.href = lienzo.toDataURL("image/png");
    a.download = `qr-${_slugEnlace}.png`;
    a.click();
}