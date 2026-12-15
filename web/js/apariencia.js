// Pantalla de apariencia: datos y colores de la página pública, con vista previa en vivo.
// El logo y la portada se suben en la Fase 3c; el slug (la dirección) lo asigna el administrador.
const CAMPOS_AP = ["ap-nombre", "ap-whatsapp", "ap-mensaje", "ap-instagram", "ap-direccion",
                   "ap-plantilla", "ap-tema", "ap-color-principal", "ap-color-fondo"];
const FONDO_CLARO = "#ffffff";
const FONDO_OSCURO = "#1c1c1e";
let _apListo = false;   // los escuchas de la vista previa se agregan una sola vez

async function abrirApariencia() {
    try {
        const a = await api("/panel/apariencia");
        document.getElementById("ap-nombre").value = a.nombre || "";
        document.getElementById("ap-whatsapp").value = _whatsappBonito(a.whatsapp);
        document.getElementById("ap-mensaje").value = a.mensaje_bienvenida || "";
        document.getElementById("ap-instagram").value = a.instagram || "";
        document.getElementById("ap-direccion").value = a.direccion || "";
        document.getElementById("ap-plantilla").value = a.plantilla || "clasica";
        document.getElementById("ap-tema").value = a.tema || "claro";
        document.getElementById("ap-color-principal").value = a.color_principal || "#b8891a";
        document.getElementById("ap-color-fondo").value = a.color_fondo || FONDO_CLARO;
        _pintarPreview();
        _pintarImagen("logo", a.logo_url);
        _pintarImagen("portada", a.portada_url);
        if (!_apListo) {
            CAMPOS_AP.forEach(id => document.getElementById(id).addEventListener("input", _pintarPreview));
            document.getElementById("ap-tema").addEventListener("change", _ajustarFondoAlTema);
            _apListo = true;
        }
    } catch (e) {
        mostrarToast(e.message, true);
    }
}

function _whatsappBonito(numero) {   // "522281234567" -> "228 123 4567"
    const d = String(numero || "").replace(/\D/g, "").slice(-10);
    return d.length === 10 ? d.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3") : "";
}

// Al cambiar de tema, si el fondo sigue siendo el de fábrica del otro tema, se cambia al del nuevo.
function _ajustarFondoAlTema() {
    const campo = document.getElementById("ap-color-fondo");
    const tema = document.getElementById("ap-tema").value;
    if (tema === "oscuro" && campo.value.toLowerCase() === FONDO_CLARO) campo.value = FONDO_OSCURO;
    if (tema === "claro" && campo.value.toLowerCase() === FONDO_OSCURO) campo.value = FONDO_CLARO;
    _pintarPreview();
}

function _esClaro(hex) {   // ¿el color es claro? (para elegir texto negro o blanco encima)
    const n = parseInt(hex.slice(1), 16);
    const luz = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
    return luz > 0.55;
}

function _luminancia(hex) {
    const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
        .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}

function _contraste(a, b) {
    const [mayor, menor] = [_luminancia(a), _luminancia(b)].sort((x, y) => y - x);
    return (mayor + 0.05) / (menor + 0.05);
}

function _textoSobre(hex) {   // misma regla que la página pública
    const l = _luminancia(hex);
    return (l + 0.05) / (_luminancia("#212529") + 0.05) >= 1.05 / (l + 0.05) ? "#212529" : "#ffffff";
}

// Solo avisa, no bloquea: el dueño decide. Usa el mismo texto (oscuro o blanco) que pone la página pública.
function _avisoContraste(principal, fondo) {
    const textoBoton = _textoSobre(principal);
    if (_contraste(principal, textoBoton) < 4.5) return "Las letras de los botones se leerán con dificultad sobre este color principal. Prueba uno más oscuro o más claro.";
    if (_contraste(principal, fondo) < 3) return "El color principal casi no se distingue del fondo: los botones y lo que elija el cliente se verán apagados.";
    return "";
}

function _pintarPreview() {
    const principal = document.getElementById("ap-color-principal").value;
    const fondo = document.getElementById("ap-color-fondo").value;
    const caja = document.getElementById("ap-preview");
    caja.dataset.plantilla = document.getElementById("ap-plantilla").value;
    caja.style.setProperty("--ap-principal", principal);
    caja.style.setProperty("--ap-fondo", fondo);
    caja.style.setProperty("--ap-texto", _esClaro(fondo) ? "#212529" : "#ffffff");
    caja.style.setProperty("--ap-boton-texto", _textoSobre(principal));
    document.getElementById("ap-prev-nombre").textContent = document.getElementById("ap-nombre").value.trim() || "Tu negocio";
    document.getElementById("ap-prev-mensaje").textContent = document.getElementById("ap-mensaje").value.trim() || "Agenda tu cita en línea";
    document.getElementById("ap-contraste").textContent = _avisoContraste(principal, fondo);
}

function _leerApariencia() {   // devuelve { datos } o { error }
    const nombre = document.getElementById("ap-nombre").value.trim();
    if (!nombre) return { error: "Escribe el nombre del negocio." };

    let whatsapp = document.getElementById("ap-whatsapp").value.replace(/\D/g, "");
    if (whatsapp.length === 12 && whatsapp.startsWith("52")) whatsapp = whatsapp.slice(2);
    if (whatsapp && whatsapp.length !== 10) return { error: "El WhatsApp debe tener 10 dígitos." };

    const texto = id => document.getElementById(id).value.trim() || null;
    return {
        datos: {
            nombre,
            whatsapp: whatsapp || null,
            plantilla: document.getElementById("ap-plantilla").value,
            tema: document.getElementById("ap-tema").value,
            color_principal: document.getElementById("ap-color-principal").value,
            color_fondo: document.getElementById("ap-color-fondo").value,
            mensaje_bienvenida: texto("ap-mensaje"),
            instagram: texto("ap-instagram"),
            direccion: texto("ap-direccion"),
        }
    };
}

async function guardarApariencia() {
    const { datos, error } = _leerApariencia();
    if (error) { mostrarToast(error, true); return; }
    const boton = document.getElementById("btn-guardar-apariencia");
    boton.disabled = true;
    try {
        await api("/panel/apariencia", "PUT", datos);
        document.getElementById("nombre-negocio").textContent = datos.nombre;   // el menú muestra el nombre nuevo
        document.title = `${datos.nombre} · Agenda Ya`;
        mostrarToast("Apariencia guardada");
    } catch (e) {
        mostrarToast(e.message, true);
    } finally {
        boton.disabled = false;
    }
}


// ───────── Logo y portada (se guardan al elegir el archivo) ─────────
const LADO_MAXIMO = { logo: 300, portada: 1080 };   // pixeles del lado más largo

function _pintarImagen(tipo, url) {
    const img = document.getElementById(`ap-${tipo}-vista`);
    if (url) img.src = url.startsWith("/publico/") ? API_URL + url : url;
    img.classList.toggle("d-none", !url);
    document.getElementById(`ap-${tipo}-quitar`).classList.toggle("d-none", !url);
}

// Reduce la foto en el celular antes de subirla (una foto de cámara pesa varios MB).
function _reducirImagen(archivo, tipo) {
    return new Promise((resolver, rechazar) => {
        const img = new Image();
        const temporal = URL.createObjectURL(archivo);
        img.onload = () => {
            URL.revokeObjectURL(temporal);
            const escala = Math.min(1, LADO_MAXIMO[tipo] / Math.max(img.width, img.height));
            const lienzo = document.createElement("canvas");
            lienzo.width = Math.round(img.width * escala);
            lienzo.height = Math.round(img.height * escala);
            lienzo.getContext("2d").drawImage(img, 0, 0, lienzo.width, lienzo.height);
            const listo = b => b ? resolver(b) : rechazar(new Error("No se pudo leer la imagen"));
            // WebP pesa menos y conserva la transparencia. Si el navegador no lo sabe crear (algunos iPhone),
            // se usa lo de siempre: PNG para el logo y JPG para la portada.
            lienzo.toBlob(webp => {
                if (webp && webp.type === "image/webp") return resolver(webp);
                lienzo.toBlob(listo, tipo === "logo" ? "image/png" : "image/jpeg", 0.8);
            }, "image/webp", 0.8);
        };
        img.onerror = () => {
            URL.revokeObjectURL(temporal);
            rechazar(new Error("No se pudo leer la imagen. Usa JPG, PNG o WEBP."));
        };
        img.src = temporal;
    });
}

async function subirImagen(tipo, campo) {
    const archivo = campo.files[0];
    if (!archivo) return;
    campo.disabled = true;
    try {
        const cuerpo = new FormData();
        cuerpo.append("archivo", await _reducirImagen(archivo, tipo), tipo);
        // No se usa api() porque esa manda JSON
        const res = await fetch(`${API_URL}/panel/imagen/${tipo}`, { method: "PUT", body: cuerpo });
        const datos = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(typeof datos.detail === "string" ? datos.detail : "No se pudo subir la imagen");
        _pintarImagen(tipo, datos.url);
        mostrarToast("Imagen guardada");
    } catch (e) {
        mostrarToast(e.message, true);
    } finally {
        campo.disabled = false;
        campo.value = "";
    }
}

async function quitarImagen(tipo) {
    try {
        await api(`/panel/imagen/${tipo}`, "DELETE");
        _pintarImagen(tipo, null);
        mostrarToast("Imagen eliminada");
    } catch (e) {
        mostrarToast(e.message, true);
    }
}