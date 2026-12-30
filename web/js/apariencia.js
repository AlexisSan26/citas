// Pantalla de apariencia: datos y colores de la página pública, con vista previa en vivo.
// El logo se confirma en el editor. La portada se guarda al elegirla.
const CAMPOS_AP = ["ap-nombre", "ap-whatsapp", "ap-mensaje", "ap-instagram", "ap-direccion",
                   "ap-plantilla", "ap-color-principal", "ap-color-fondo"];
const FONDO_CLARO = "#ffffff";
let _apGuardado = null;   // lo último cargado o guardado, para saber si hay cambios sin guardar
let _apServidor = null;
let _apReq = 0;
let _apGuardando = false;
let _apListo = false;   // los escuchas de la vista previa se agregan una sola vez
let _apImagenes = { logo: null, portada: null };   // direcciones de las imágenes guardadas, para la vista previa
let _apServicios = [];                              // servicios activos del negocio (si no hay, se muestran de ejemplo)
let _vpListo = false;                               // el marco ya cargó y puede recibir datos
let _timerVistaPrevia = null;
const SERVICIOS_EJEMPLO = [
    { id: -1, nombre: "Corte de cabello", duracion_min: 30, precio: 120 },
    { id: -2, nombre: "Barba", duracion_min: 20, precio: 80 },
];

// Selector de color propio: se ve igual en celular y en computadora (el de Android es muy limitado).
async function iniciarSelectorColor() {
    try {
        await cargarBibliotecaPanel("color");
    } catch {
        // El selector nativo sigue disponible si no se pudo leer la biblioteca.
        for (const campo of document.querySelectorAll(".ap-color")) {
            campo.readOnly = false;
            campo.type = "color";
        }
        return;
    }
    Coloris({
        wrap: false, el: ".ap-color", alpha: false, format: "hex",
        theme: "large", themeMode: "light", focusInput: false,
        closeButton: true, closeLabel: "Listo",
        swatches: ["#000000", "#ffffff", "#1c1c1e", "#b8891a", "#9e2a3f", "#5c2a32", "#fce7e7", "#1d4ed8", "#0f766e", "#6d28d9"],
    });
}

function _pintarMuestrasColor() {   // cada campo se pinta de su color y muestra su código
    ["ap-color-principal", "ap-color-fondo"].forEach(id => {
        const campo = document.getElementById(id);
        campo.style.backgroundColor = campo.value;
        campo.style.color = _textoSobre(campo.value);
    });
}

function _firmaFormularioAp() {
    return JSON.stringify(CAMPOS_AP.map(id => document.getElementById(id).value));
}

function _pintarFormularioAp(a) {
    document.getElementById("ap-nombre").value = a.nombre || "";
    document.getElementById("ap-whatsapp").value = _whatsappBonito(a.whatsapp);
    document.getElementById("ap-mensaje").value = a.mensaje_bienvenida || "";
    document.getElementById("ap-instagram").value = a.instagram || "";
    document.getElementById("ap-direccion").value = a.direccion || "";
    _marcarPlantilla(a.plantilla || "clasica");
    document.getElementById("ap-color-principal").value = a.color_principal || "#b8891a";
    document.getElementById("ap-color-fondo").value = a.color_fondo || FONDO_CLARO;
    _apServidor = a;
    _apGuardado = _firmaFormularioAp();
    _pintarPreview();
}

async function abrirApariencia() {
    llenarZonas(document.getElementById("ap-zona"), sesionCachePanel.zona);
    document.getElementById("ap-zona-msg").textContent = "Las citas conservan su hora. Suscripción en hora del centro.";
    const sesion = sesionCachePanel;
    const req = ++_apReq;
    const vigente = () => cachePanelVigente(sesion) && req === _apReq && document.body.dataset.pantalla === "apariencia";
    const marco = document.getElementById("ap-marco");
    if (!marco.getAttribute("src")) marco.src = marco.dataset.src;
    if (!_apListo) {
        iniciarSelectorColor();
        CAMPOS_AP.forEach(id => document.getElementById(id).addEventListener("input", _pintarPreview));
        _apListo = true;
    }

    const boton = document.getElementById("btn-guardar-apariencia");
    boton.disabled = true;
    const pintar = a => {
        if (!hayCambiosApariencia()) _pintarFormularioAp(a);
        _pintarImagen("logo", a.logo_url);
        _pintarImagen("portada", a.portada_url);
    };
    const guardado = pintarCachePanel(["/panel/apariencia"], pintar);
    const controles = document.querySelectorAll("#ap-sec-datos input, #ap-sec-diseno input, #ap-sec-diseno button");
    controles.forEach(el => { el.disabled = !guardado && !_apServidor; });
    const pintarServicios = servicios => {
        _apServicios = servicios.filter(s => s.activo)
            .map(({ id, nombre, duracion_min, precio }) => ({ id, nombre, duracion_min, precio }));
        _enviarVistaPrevia();
    };
    pintarCachePanel(["/panel/servicios"], pintarServicios);
    leerCachePanel("/panel/servicios").then(servicios => {
        if (vigente()) pintarServicios(servicios);
    }).catch(() => {});   // sin servicios disponibles se mantiene la vista previa actual

    try {
        const a = await leerCachePanel("/panel/apariencia", { forzar: true });
        if (!vigente()) return;
        pintar(a);
        sincronizarFichaApariencia(sesion, a);
        controles.forEach(el => { el.disabled = false; });
        boton.disabled = _apGuardando;
    } catch (e) {
        if (vigente() && sesion.arrancando) throw e;
        if (vigente()) mostrarToast(e.message, true);
    }
}

function _whatsappBonito(numero) {   // "522281234567" -> "228 123 4567"
    const d = String(numero || "").replace(/\D/g, "").slice(-10);
    return d.length === 10 ? d.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3") : "";
}

function verSeccionAp(cual) {
    document.querySelectorAll(".ap-seccion").forEach(c => c.classList.toggle("oculto", c.id !== `ap-sec-${cual}`));
    document.querySelectorAll(".pestanas [data-seccion]").forEach(b => {
        b.classList.toggle("activo", b.dataset.seccion === cual);
        b.setAttribute("aria-selected", b.dataset.seccion === cual);
    });
}

function _marcarPlantilla(cual) {
    document.getElementById("ap-plantilla").value = cual;
    document.querySelectorAll(".plantilla").forEach(b => {
        b.classList.toggle("activo", b.dataset.plantilla === cual);
        b.setAttribute("aria-pressed", b.dataset.plantilla === cual);
    });
}

function elegirPlantilla(cual) {
    _marcarPlantilla(cual);
    _pintarPreview();
}

function hayCambiosApariencia() {
    return _apGuardado !== null && _firmaFormularioAp() !== _apGuardado;
}

window.addEventListener("beforeunload", e => { if (hayCambiosApariencia()) e.preventDefault(); });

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

// Lo que se manda al marco tiene la misma forma que lo que responde /publico/{slug}, para que la página lo trate igual.
function _datosVistaPrevia() {
    const texto = id => document.getElementById(id).value.trim();
    const digitos = texto("ap-whatsapp").replace(/\D/g, "").slice(-10);
    return {
        nombre: texto("ap-nombre") || "Tu negocio",
        mensaje_bienvenida: texto("ap-mensaje"),
        instagram: texto("ap-instagram"),
        direccion: texto("ap-direccion"),
        whatsapp: digitos.length === 10 ? "52" + digitos : "",
        plantilla: document.getElementById("ap-plantilla").value,
        color_principal: document.getElementById("ap-color-principal").value,
        color_fondo: document.getElementById("ap-color-fondo").value,
        logo_url: _apImagenes.logo,
        portada_url: _apImagenes.portada,
        servicios: _apServicios.length ? _apServicios : SERVICIOS_EJEMPLO,
        prestadores: [],
    };
}

function _enviarVistaPrevia() {
    clearTimeout(_timerVistaPrevia);
    _timerVistaPrevia = setTimeout(() => {   // espera un instante para no repintar en cada letra que se escribe
        const marco = document.getElementById("ap-marco");
        if (_vpListo && marco && marco.contentWindow) {
            marco.contentWindow.postMessage({ tipo: "vista-previa", negocio: _datosVistaPrevia() }, window.location.origin);
        }
    }, 120);
}

window.addEventListener("message", e => {   // la página del marco avisa cuando ya puede recibir datos
    const marco = document.getElementById("ap-marco");
    if (e.origin !== window.location.origin || !marco || e.source !== marco.contentWindow) return;
    if (e.data && e.data.tipo === "vista-previa-lista") { _vpListo = true; _enviarVistaPrevia(); }
});

function _pintarPreview() {
    const principal = document.getElementById("ap-color-principal").value;
    const fondo = document.getElementById("ap-color-fondo").value;
    _pintarMuestrasColor();
    document.getElementById("ap-contraste").textContent = _avisoContraste(principal, fondo);
    _enviarVistaPrevia();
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
            tema: _esClaro(document.getElementById("ap-color-fondo").value) ? "claro" : "oscuro",   // sale del fondo elegido
            color_principal: document.getElementById("ap-color-principal").value,
            color_fondo: document.getElementById("ap-color-fondo").value,
            mensaje_bienvenida: texto("ap-mensaje"),
            instagram: texto("ap-instagram"),
            direccion: texto("ap-direccion"),
        }
    };
}

async function guardarApariencia() {
    const boton = document.getElementById("btn-guardar-apariencia");
    if (boton.disabled || !_apServidor) return;
    const { datos, error } = _leerApariencia();
    if (error) { mostrarToast(error, true); return; }
    const sesion = sesionCachePanel;
    const firma = _firmaFormularioAp();
    const ruta = "/panel/apariencia";
    _apGuardando = boton.disabled = true;
    try {
        const actual = await refrescarAntesDeGuardarPanel(ruta, sesion);
        if (!cachePanelVigente(sesion) || document.body.dataset.pantalla !== "apariencia" || firma !== _firmaFormularioAp()) return;
        if (Object.keys(datos).some(campo => actual[campo] !== _apServidor[campo])) {
            throw new Error("La apariencia cambió en otro dispositivo. Conserva tus cambios y vuelve a abrir Apariencia para cargar la versión actual.");
        }
        if (datos.whatsapp && "52" + datos.whatsapp !== actual.whatsapp) {
            const vigente = contextoDialogo(() => [_apServidor, _firmaFormularioAp()]);
            const repetir = await pedirDecision({ titulo: "Confirmar WhatsApp", accion: "Guardar cambios",
                mensaje: "Repite los 10 dígitos del nuevo WhatsApp del negocio.", telefono: "", origen: boton, vigente });
            if (repetir === null || !vigente()) return;
            if (repetir.replace(/\D/g, "") !== datos.whatsapp) throw new Error("Los números de WhatsApp no coinciden.");
        }
        const logoAntes = _apImagenes.logo;
        await escribirPanel(ruta, "PUT", datos);
        if (_apImagenes.logo === logoAntes) _pintarImagen("logo", actual.logo_url);
        _apGuardado = firma;
        _apServidor = { ...actual, ...datos, whatsapp: datos.whatsapp ? "52" + datos.whatsapp : null };
        sincronizarFichaApariencia(sesion, { ..._apServidor, logo_url: _apImagenes.logo });
        leerCachePanel(ruta).catch(() => {});
        mostrarToast("Apariencia guardada");
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
    } finally {
        if (sesion === sesionCachePanel) {
            _apGuardando = false;
            boton.disabled = false;
        }
    }
}

function sincronizarFichaApariencia(sesion, actual) {
    if (!cachePanelVigente(sesion)) return;
    const ficha = fichaPanel();
    guardarFichaPanel(sesion, {
        nombre_negocio: actual.nombre ?? ficha?.nombre_negocio,
        slug: actual.slug ?? ficha?.slug,
        logo_url: Object.hasOwn(actual, "logo_url") ? actual.logo_url : ficha?.logo_url,
    });
    pintarFichaPanel(fichaPanel());
}

function _actualizarLogoPanel(sesion, tipo, url, actual) {
    _pintarImagen(tipo, url);
    if (tipo === "logo") {
        sincronizarFichaApariencia(sesion, {
            ...actual,
            nombre: fichaPanel()?.nombre_negocio ?? actual.nombre,
            logo_url: url,
        });
    }
    leerCachePanel("/panel/apariencia").catch(() => {});
}

async function _revisarImagenPanel(sesion, tipo) {
    if (!_apServidor) throw new Error("Espera a que cargue Apariencia.");
    const actual = await refrescarAntesDeGuardarPanel("/panel/apariencia", sesion);
    if (!cachePanelVigente(sesion)) throw new Error("Sesión expirada");
    if ((actual[`${tipo}_url`] || null) !== _apImagenes[tipo]) {
        _pintarImagen(tipo, actual[`${tipo}_url`]);
        if (tipo === "logo") sincronizarFichaApariencia(sesion, actual);
        throw new Error("La imagen cambió en otro dispositivo. Revisa la imagen actual y vuelve a intentarlo.");
    }
    return actual;
}

// ───────── Logo y portada ─────────
function _pintarImagen(tipo, url) {
    _apImagenes[tipo] = url || null;
    _enviarVistaPrevia();
    const img = document.getElementById(`ap-${tipo}-vista`);
    if (url) img.src = url.startsWith("/publico/") ? API_URL + url : url;
    else img.removeAttribute("src");
    img.classList.toggle("d-none", !url);
    document.getElementById(`ap-${tipo}-quitar`).classList.toggle("d-none", !url);
}

async function _leerFoto(archivo) {
    const foto = new Image();
    const temporal = URL.createObjectURL(archivo);
    try {
        foto.src = temporal;
        await foto.decode();
        return foto;
    } catch {
        throw new Error("No se pudo leer la imagen. Usa JPG, PNG o WEBP.");
    } finally {
        URL.revokeObjectURL(temporal);
    }
}

function _archivoLienzo(lienzo, formato) {
    return new Promise((resolver, rechazar) => {
        lienzo.toBlob(blob => blob ? resolver(blob) : rechazar(new Error("No se pudo preparar la imagen.")),
            formato, 0.8);
    });
}

async function _reducirPortada(foto) {
    const escala = Math.min(1, 1080 / Math.max(foto.width, foto.height));
    const lienzo = document.createElement("canvas");
    lienzo.width = Math.max(1, Math.round(foto.width * escala));
    lienzo.height = Math.max(1, Math.round(foto.height * escala));
    lienzo.getContext("2d").drawImage(foto, 0, 0, lienzo.width, lienzo.height);
    const webp = await _archivoLienzo(lienzo, "image/webp");
    return webp.type === "image/webp" ? webp : _archivoLienzo(lienzo, "image/jpeg");
}

// Solo para el recorte pequeño (máximo 512 px). Exportarlo al confirmar evita
// que el navegador posponga toBlob mientras el diálogo ya está oculto.
function _pngLogo(lienzo) {
    const base64 = lienzo.toDataURL("image/png").split(",")[1];
    if (!base64) throw new Error("No se pudo preparar el logo.");
    const datos = atob(base64);
    const bytes = new Uint8Array(datos.length);
    for (let i = 0; i < datos.length; i++) bytes[i] = datos.charCodeAt(i);
    return new Blob([bytes], { type: "image/png" });
}

async function _editarLogo(foto) {
    const editor = document.getElementById("ap-editor-logo");
    const lienzo = document.getElementById("ap-recorte");
    const ctx = lienzo.getContext("2d", { willReadFrequently: true });
    const muestras = editor.querySelectorAll(".ap-muestras canvas");
    const zoom = document.getElementById("ap-zoom");
    const brillo = document.getElementById("ap-brillo");
    const eventos = new AbortController();
    const opciones = { signal: eventos.signal };
    const lado = lienzo.width;
    let x = foto.width / 2, y = foto.height / 2, arrastre = null;
    const corte = () => Math.min(foto.width, foto.height) * 100 / zoom.valueAsNumber;

    function pintar() {
        const l = corte();
        x = Math.max(l / 2, Math.min(foto.width - l / 2, x));
        y = Math.max(l / 2, Math.min(foto.height - l / 2, y));
        ctx.clearRect(0, 0, lado, lado);
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(foto, x - l / 2, y - l / 2, l, l, 0, 0, lado, lado);
        // Aplicar el brillo al recorte original, sin acumular cambios ni alterar el alfa.
        const factor = brillo.valueAsNumber / 100;
        if (factor !== 1) {
            const pixeles = ctx.getImageData(0, 0, lado, lado);
            const datos = pixeles.data;
            for (let i = 0; i < datos.length; i += 4) {
                datos[i] *= factor;
                datos[i + 1] *= factor;
                datos[i + 2] *= factor;
            }
            ctx.putImageData(pixeles, 0, 0);
        }
        document.getElementById("ap-zoom-valor").value = zoom.value + "%";
        document.getElementById("ap-brillo-valor").value = brillo.value + "%";
        for (const vista of muestras) {
            const mini = vista.getContext("2d");
            mini.clearRect(0, 0, vista.width, vista.height);
            // El círculo simula una máscara que solo deja visible la zona central.
            const margen = vista === muestras[1] ? lado * 0.1 : 0;
            mini.drawImage(lienzo, margen, margen, lado - margen * 2, lado - margen * 2,
                0, 0, vista.width, vista.height);
        }
    }

    function restablecer() {
        x = foto.width / 2;
        y = foto.height / 2;
        zoom.value = brillo.value = "100";
        pintar();
    }

    editor.addEventListener("input", pintar, opciones);
    document.getElementById("ap-reiniciar").addEventListener("click", restablecer, opciones);
    lienzo.addEventListener("pointerdown", e => {
        if (!e.isPrimary || e.button !== 0) return;
        lienzo.setPointerCapture(e.pointerId);
        arrastre = { id: e.pointerId, x: e.clientX, y: e.clientY };
    }, opciones);
    lienzo.addEventListener("pointermove", e => {
        if (e.pointerId !== arrastre?.id) return;
        const escala = corte() / lienzo.getBoundingClientRect().width;
        x -= (e.clientX - arrastre.x) * escala;
        y -= (e.clientY - arrastre.y) * escala;
        arrastre.x = e.clientX;
        arrastre.y = e.clientY;
        pintar();
    }, opciones);
    lienzo.addEventListener("lostpointercapture", () => { arrastre = null; }, opciones);
    lienzo.addEventListener("keydown", e => {
        const paso = corte() / 40;
        if (e.key === "ArrowLeft") x += paso;
        else if (e.key === "ArrowRight") x -= paso;
        else if (e.key === "ArrowUp") y += paso;
        else if (e.key === "ArrowDown") y -= paso;
        else return;
        e.preventDefault();
        pintar();
    }, opciones);

    try {
        restablecer();
        editor.returnValue = "cancelar";
        editor.showModal();
        await new Promise(resolve => editor.addEventListener("close", resolve, { once: true }));
        if (editor.returnValue !== "guardar") return null;
        document.getElementById("ap-logo-estado").textContent = "Guardando logo…";
        const png = _pngLogo(lienzo);
        if (png.size <= 1024 * 1024) return png;
        // Un PNG con transparencia y mucho detalle puede rebasar el límite de 1 MB.
        const chico = document.createElement("canvas");
        chico.width = chico.height = 480;
        chico.getContext("2d").drawImage(lienzo, 0, 0, 480, 480);
        return _pngLogo(chico);
    } finally {
        eventos.abort();
        for (const canvas of [lienzo, ...muestras]) {
            canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
        }
    }
}

async function subirImagen(tipo, campo) {
    const archivo = campo.files[0];
    if (!archivo || campo.disabled) return;
    const sesion = sesionCachePanel;
    const quitar = document.getElementById(`ap-${tipo}-quitar`);
    campo.disabled = quitar.disabled = true;
    try {
        const foto = await _leerFoto(archivo);
        if (!cachePanelVigente(sesion) || document.body.dataset.pantalla !== "apariencia") return;
        const imagen = tipo === "logo" ? await _editarLogo(foto) : await _reducirPortada(foto);
        if (!imagen || !cachePanelVigente(sesion)) return;
        const cuerpo = new FormData();
        cuerpo.append("archivo", imagen, tipo);
        const actual = await _revisarImagenPanel(sesion, tipo);
        const ruta = `/panel/imagen/${tipo}`;
        const datos = await guardarCambioPanel(ruta, async () => {
            const res = await fetch(API_URL + ruta, { method: "PUT", body: cuerpo });
            const respuesta = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(typeof respuesta.detail === "string" ? respuesta.detail : "No se pudo subir la imagen");
            return respuesta;
        });
        _actualizarLogoPanel(sesion, tipo, datos.url, actual);
        mostrarToast("Imagen guardada");
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
    } finally {
        campo.disabled = quitar.disabled = false;
        campo.value = "";
        if (tipo === "logo") document.getElementById("ap-logo-estado").textContent = "";
    }
}

async function quitarImagen(tipo) {
    const sesion = sesionCachePanel;
    const campo = document.getElementById(`ap-${tipo}-archivo`);
    const quitar = document.getElementById(`ap-${tipo}-quitar`);
    if (quitar.disabled) return;
    campo.disabled = quitar.disabled = true;
    try {
        const actual = await _revisarImagenPanel(sesion, tipo);
        await escribirPanel(`/panel/imagen/${tipo}`, "DELETE");
        _actualizarLogoPanel(sesion, tipo, null, actual);
        mostrarToast("Imagen eliminada");
    } catch (e) {
        if (cachePanelVigente(sesion)) mostrarToast(e.message, true);
    } finally {
        campo.disabled = quitar.disabled = false;
    }
}


async function cambiarZona(boton) {
    const sesion = sesionCachePanel;
    const selector = document.getElementById("ap-zona");
    const zona = selector.value;
    const msg = document.getElementById("ap-zona-msg");
    if (!zona || zona === sesion.zona) {
        msg.textContent = "Elige una zona diferente.";
        return;
    }
    boton.disabled = selector.disabled = true;
    const guardar = confirmar => api("/panel/zona", "PUT", { zona_horaria: zona, confirmar });
    try {
        try {
            await guardar();
        } catch (e) {
            const aviso = e.cambioZona;
            if (!aviso) throw e;
            if (!cachePanelVigente(sesion) || document.body.dataset.pantalla !== "apariencia") return;
            const revision = aviso.revisar.length ? "\nRevisa estas horas por el cambio estacional · " + aviso.revisar.join(", ") : "";
            const vigente = contextoDialogo(() => [selector.value, sesion.zona]);
            if (!await pedirDecision({ titulo: `¿Cambiar a ${ZONAS_MX[zona]}?`, accion: "Cambiar zona", vigente, origen: boton,
                mensaje: `Hay ${aviso.cantidad} citas pendientes. Conservarán su fecha y hora local. Avisa a tus clientes.${revision}` })
                || !vigente() || selector.value !== zona) return;
            await guardar(aviso.confirmar);
        }
        if (!cachePanelVigente(sesion)) return;
        sesion.zona = zona;
        sesion.datos.delete("/yo");
        document.getElementById("onboarding-lista").replaceChildren();
        pintarFichaPanel(fichaPanel());
        msg.textContent = "Zona guardada. Se conservaron todas las horas.";
        if (document.body.dataset.pantalla === "agenda") abrirAgenda();
    } catch (e) {
        if (cachePanelVigente(sesion)) msg.textContent = e.message;
    } finally {
        boton.disabled = selector.disabled = false;
    }
}
