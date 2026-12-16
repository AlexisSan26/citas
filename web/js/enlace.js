// Pantalla "Mi enlace": la dirección de la página de citas del negocio, para copiarla o imprimir su QR.
let _slugEnlace = null;

async function abrirEnlace() {
    const campo = document.getElementById("enlace-url");
    const caja = document.getElementById("enlace-qr");
    campo.value = "";
    caja.innerHTML = "";
    document.getElementById("enlace-wa").removeAttribute("href");
    try {
        const yo = await api("/yo");
        _slugEnlace = yo.slug;
        const url = urlDeNegocio(yo.slug);
        campo.value = url;
        document.getElementById("enlace-wa").href = `https://wa.me/?text=${encodeURIComponent(`Agenda tu cita en ${yo.nombre_negocio}: ${url}`)}`;
        if (typeof QRCode === "undefined") {   // no cargó la librería: el enlace sigue sirviendo
            caja.textContent = "No se pudo generar el QR. Revisa tu internet y recarga.";
            return;
        }
        new QRCode(caja, { text: url, width: 600, height: 600, correctLevel: QRCode.CorrectLevel.M });
    } catch (e) {
        mostrarToast(e.message, true);
    }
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