// Página pública de citas, parte 1: arranque, apariencia del negocio y los pasos 1 a 4
// (servicio, prestador, día y hora). Los pasos siguientes viven en cita-confirmar.js y cita-mi-cita.js.

// Dirección pública de un negocio: /elfilo en producción, cita.html?n=elfilo al probar en local o por la red local.
function urlDeNegocio(slug) {
    const h = window.location.hostname;
    const local = !["agenda.sancodex.com", "citas.sancodex.com"].includes(h);
    return local
        ? new URL(`cita.html?n=${encodeURIComponent(slug)}`, window.location.href).href
        : `https://citas.sancodex.com/${encodeURIComponent(slug)}`;
}

// Nombres que no pueden ser un negocio (rutas del sitio). Deben coincidir con functions/[slug].js
const SLUGS_RESERVADOS = ["panel", "negocio", "cita", "index", "admin", "api", "css", "js", "static", "assets", "privacidad",
    "cuenta", "vendor", "icons", "www", "agenda", "citas", "caja", "paginas", "mail", "app"];

const DIAS_A_MOSTRAR = 30;
let _slug = null;
let _negocio = null;
const _sel = { servicio: null, servicioRaiz: null, prestador: null, fecha: null, hora: null,
    extrasIds: [], cotizacionToken: null, precioTotal: null, duracionTotal: null };
let _horasReq = 0;
let _cotizacionReq = 0;
const MAX_EXTRAS_PUBLICOS = 20;

// ───────── Utilidades ─────────
function esc(texto) {
    return String(texto ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const $ = id => document.getElementById(id);
const _dinero = n => Number(n).toLocaleString("es-MX", { style: "currency", currency: "MXN", minimumFractionDigits: 0, maximumFractionDigits: 2 });
const hoyMX = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/Mexico_City" });   // AAAA-MM-DD

function sumarDias(fechaISO, n) {
    const d = new Date(fechaISO + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
}

function fechaLarga(fechaISO) {
    return new Date(fechaISO + "T12:00:00Z")
        .toLocaleDateString("es-MX", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
}

// Esta página es pública: no manda el token del panel ni ninguna credencial.
async function apiPublica(ruta, metodo = "GET", cuerpo = null) {
    const opciones = { redirect: "error", method: metodo };
    if (cuerpo !== null) {
        opciones.headers = { "Content-Type": "application/json" };
        opciones.body = JSON.stringify(cuerpo);
    }
    let res;
    try {
        res = await fetch(`${API_URL}${ruta}`, opciones);
    } catch (e) {
        throw new Error("Sin conexión con el servidor. Revisa tu internet.");
    }
    const datos = await res.json().catch(() => ({}));
    if (!res.ok) {
        const codigo = res.headers?.get("X-Codigo-Reserva");
        if (res.status === 429) {
            const limite = codigo === "LIMITE_DIARIO" ? "Alcanzaste el límite diario de intentos." : "Demasiados intentos.";
            const segundos = Number(res.headers?.get("Retry-After"));
            const espera = Number.isSafeInteger(segundos) && segundos > 0
                ? `Vuelve a intentarlo en ${segundos} ${segundos === 1 ? "segundo" : "segundos"}.`
                : "Inténtalo más tarde o contacta al negocio.";
            throw Object.assign(new Error(`${limite} ${espera}`), { codigo, status: 429 });
        }
        const detalle = Array.isArray(datos.detail) ? datos.detail.map(d => d.msg).join(". ") : datos.detail;
        throw Object.assign(new Error(detalle || "Algo salió mal. Intenta de nuevo."), { codigo, status: res.status });
    }
    return datos;
}

// ───────── Vistas ─────────
let _timerLento = null;   // aviso de «tarda más de lo normal»; se cancela en cuanto se muestra cualquier vista

function mostrarVista(id, enfocar = true) {
    clearTimeout(_timerLento);
    document.querySelectorAll(".vista").forEach(v => v.classList.remove("activa"));
    const vista = $(id);
    vista.classList.add("activa");
    window.scrollTo(0, 0);
    if (enfocar && !document.documentElement.classList.contains("vista-previa")) {
        vista.querySelector("h2[tabindex]")?.focus({ preventScroll: true });
    }
}

function mostrarError(texto, reintentable = false) {
    $("error-texto").textContent = texto;
    $("btn-reintentar").classList.toggle("oculto", !reintentable);   // solo cuando volver a intentar puede servir (sin internet, servidor dormido)
    mostrarVista("vista-error");
}

function _revelar(idPaso) {   // muestra un paso y baja hasta él (cómodo en el celular)
    const paso = $(idPaso);
    const estabaOculto = paso.classList.contains("oculto");
    paso.classList.remove("oculto");
    actualizarResumenReserva(idPaso.slice("paso-".length));
    if (idPaso === "paso-dia") actualizarFlechasFechas("tira-dias");
    if (estabaOculto) {
        paso.querySelector("h3[tabindex]")?.focus({ preventScroll: true });
        paso.scrollIntoView({
            behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
            block: "start",
        });
    }
}

function _ocultarPasos(...ids) {
    ids.forEach(id => $(id).classList.add("oculto"));
}

function _marcar(contenedor, elemento) {
    $(contenedor).querySelectorAll(".sel").forEach(e => { e.classList.remove("sel"); e.setAttribute("aria-pressed", "false"); });
    elemento.classList.add("sel");
    elemento.setAttribute("aria-pressed", "true");   // la selección no depende solo del color
}

function servicioElegido() {
    const raiz = _negocio?.servicios.find(s => s.id === (_sel.servicioRaiz ?? _sel.servicio));
    if (!raiz) return null;
    return _sel.servicio === raiz.id ? raiz : raiz.variantes?.find(v => v.id === _sel.servicio) ?? null;
}

function actualizarResumenReserva(paso) {
    let anterior = true;
    const pasos = document.querySelectorAll("[data-paso-reserva]");
    pasos.forEach((item, indice) => {
        const actual = item.dataset.pasoReserva === paso;
        if (actual) {
            item.setAttribute("aria-current", "step");
            $("paso-actual").textContent = `Paso ${indice + 1} de ${pasos.length} · ${item.textContent}`;
        } else item.removeAttribute("aria-current");
        item.classList.toggle("completo", anterior && !actual);
        if (actual) anterior = false;
    });

    const resumen = $("reserva-seleccion");
    const servicio = servicioElegido();
    if (!resumen) return;
    $("seleccion-reserva").classList.toggle("con-seleccion", !!servicio);
    $("reserva-total-compacto").textContent = servicio && _sel.precioTotal != null ? _dinero(_sel.precioTotal) : "";
    if (!servicio) {
        resumen.innerHTML = "<dt>Servicio</dt><dd>Por elegir</dd>";
        return;
    }
    const raiz = _negocio.servicios.find(s => s.id === _sel.servicioRaiz);
    const extras = raiz?.extras?.filter(e => _sel.extrasIds.includes(e.id)) ?? [];
    const profesional = _negocio.prestadores?.find(p => p.id === _sel.prestador);
    const total = _sel.precioTotal;
    const duracion = _sel.duracionTotal;
    const filas = [["Servicio", _sel.servicioCotizado ?? servicio.nombre]];
    if (extras.length) filas.push(["Extras", extras.map(e => e.nombre).join(", ")]);
    if (profesional) filas.push(["Profesional", _sel.prestadorCotizado ?? profesional.nombre]);
    if (_sel.fecha) filas.push(["Fecha", fechaLarga(_sel.fecha)]);
    if (_sel.hora) filas.push(["Hora", hora12(_sel.hora)]);
    if (duracion != null) filas.push(["Duración", `${duracion} min`]);
    if (total != null) filas.push(["Total", _dinero(total)]);
    resumen.innerHTML = filas.map(([campo, valor]) =>
        `<dt>${esc(campo)}</dt><dd>${esc(valor)}</dd>`).join("");
}

// ───────── Apariencia ─────────
const FUENTES = { moderna: "Oswald:wght@500;700", elegante: "Playfair+Display:wght@700" };   // la clásica usa la del celular

function _aplicarPlantilla(plantilla) {
    document.body.dataset.plantilla = plantilla;
    if (!FUENTES[plantilla] || document.querySelector(`link[data-fuente="${plantilla}"]`)) return;   // la vista previa lo llama en cada cambio
    const hoja = document.createElement("link");
    hoja.dataset.fuente = plantilla;
    hoja.rel = "stylesheet";
    hoja.href = `https://fonts.googleapis.com/css2?family=${FUENTES[plantilla]}&display=swap`;
    document.head.appendChild(hoja);
}
// Negro o blanco mantienen al menos 4.5:1 de contraste con cualquier color sólido.
function _textoSobre(hex) {
    const canales = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
        .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    const lum = 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2];
    return (lum + 0.05) / 0.05 >= 1.05 / (lum + 0.05) ? "#000000" : "#ffffff";
}

function _urlImagen(url) {
    if (typeof url !== "string" || !url || url.trim() !== url) return null;
    try {
        const api = new URL(API_URL);
        const imagen = new URL(url, api);
        // Solo imágenes de logo/portada servidas por el endpoint público propio.
        if (imagen.origin !== api.origin || imagen.protocol !== api.protocol
            || imagen.username || imagen.password || imagen.hash
            || !/^\/publico\/[a-z0-9-]+\/imagen\/(logo|portada)$/i.test(imagen.pathname)) {
            return null;
        }
        return imagen.href;
    } catch {
        return null;
    }
}

function _asignarImagenCabecera(id, url) {
    const imagen = $(id);
    imagen.classList.toggle("oculto", !url);
    if (url) imagen.src = url;
    else imagen.removeAttribute("src");
}

function aplicarApariencia(n) {
    const raiz = document.documentElement.style;
    const textoSobreFondo = _textoSobre(n.color_fondo);
    const fondoClaro = textoSobreFondo === "#000000";
    raiz.setProperty("--principal", n.color_principal);
    raiz.setProperty("--fondo", n.color_fondo);
    raiz.setProperty("--texto", textoSobreFondo);
    raiz.setProperty("--boton-texto", _textoSobre(n.color_principal));
    raiz.colorScheme = fondoClaro ? "light" : "dark";
    raiz.setProperty("--rojo", fondoClaro ? "#c0392b" : "#ff8a80");   // el rojo de error necesita ser más claro sobre fondo oscuro
    document.querySelector('meta[name="theme-color"]').setAttribute("content", n.color_principal);
    document.title = `${n.nombre} · Agenda tu cita`;
    _aplicarPlantilla(n.plantilla);

    $("nombre").textContent = n.nombre;
    $("mensaje").textContent = n.mensaje_bienvenida || "Agenda tu cita en línea";

    const logo = _urlImagen(n.logo_url);
    _asignarImagenCabecera("logo", logo);
    $("favicon").href = logo || "icons/icon-192-v2.png";

    const portada = _urlImagen(n.portada_url);
    _asignarImagenCabecera("portada", portada);
    $("cabecera").classList.toggle("con-portada", !!portada);

    const contacto = [];
    if (n.direccion) {
        contacto.push(`<a class="contacto-ubicacion" href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(n.direccion)}" target="_blank" rel="noopener" aria-label="Ver ubicación: ${esc(n.direccion)}" title="Ubicación"><i class="bi bi-geo-alt-fill" aria-hidden="true"></i></a>`);
    }
    const instagram = (n.instagram || "").replace(/^@/, "").replace(/[^A-Za-z0-9._]/g, "");
    if (instagram) {
        contacto.push(`<a href="https://www.instagram.com/${instagram}" target="_blank" rel="noopener" aria-label="Instagram @${esc(instagram)}" title="Instagram"><i class="bi bi-instagram" aria-hidden="true"></i></a>`);
    }
    if (n.whatsapp) {
        contacto.push(`<a href="https://wa.me/${esc(n.whatsapp)}" target="_blank" rel="noopener" aria-label="WhatsApp" title="WhatsApp"><i class="bi bi-whatsapp" aria-hidden="true"></i></a>`);
    }
    $("contacto").innerHTML = contacto.join("");
    $("contacto").classList.toggle("oculto", !contacto.length);
    $("cabecera").classList.remove("oculto");
}

// ───────── Arranque ─────────
function tokenCitaValido(token) {
    return typeof token === "string" && /^[0-9a-f]{32}$/.test(token);
}

function enlaceMiCita(slug, token) {
    if (!tokenCitaValido(token)) throw new Error("Enlace de cita inválido");
    return urlDeNegocio(slug) + "#t=" + token;
}

function _leerUrl() {
    const p = new URLSearchParams(window.location.search);
    let slug = p.get("n");
    if (!slug) {   // en producción la dirección será /nombre-del-negocio
        const partes = window.location.pathname.split("/").filter(Boolean);
        if (partes.length === 1 && !partes[0].includes(".") && !SLUGS_RESERVADOS.includes(partes[0].toLowerCase())) slug = partes[0];
    }
    // El fragmento no viaja al servidor web. Los enlaces antiguos siguen abriendo.
    const fragmento = new URLSearchParams(window.location.hash.slice(1));
    const token = fragmento.get("t") ?? p.get("t");
    if (p.has("t") && tokenCitaValido(token)) {
        p.delete("t");
        const consulta = p.toString();
        const ruta = window.location.origin + window.location.pathname + (consulta ? "?" + consulta : "");
        window.history.replaceState(null, "", ruta + "#t=" + token);
    }
    return { token, slug: slug ? slug.toLowerCase().replace(/[^a-z0-9-]/g, "") : null };
}

async function iniciarPagina() {
    const pantallaAngosta = window.matchMedia("(max-width: 740px)");
    const ajustarResumen = () => { $("resumen-desplegable").open = !pantallaAngosta.matches; };
    pantallaAngosta.addEventListener?.("change", ajustarResumen);
    ajustarResumen();
    window.addEventListener("resize", () => {
        actualizarFlechasFechas("tira-dias");
        actualizarFlechasFechas("rep-tira-dias");
    });
    if (typeof iniciarVistaPrevia === "function" && iniciarVistaPrevia()) return;   // marco de «Apariencia» (cita-vista-previa.js)
    // Si el servidor estaba dormido tarda en despertar: se avisa para que el cliente no crea que falló.
    _timerLento = setTimeout(() => {
        $("cargando-lento").textContent = "Esto está tardando más de lo normal. Espera un momento y no cierres la página.";
    }, 4000);
    const { token, slug } = _leerUrl();
    if (token !== null) {   // enlace de «Mi cita» (cita-mi-cita.js)
        if (!tokenCitaValido(token)) {
            mostrarError("El enlace de tu cita no es válido.", false);
            return;
        }
        if (typeof iniciarMiCita === "function") iniciarMiCita(token);
        else mostrarError("Esta página no está disponible todavía.");
        return;
    }
    if (!slug) { mostrarError("El enlace está incompleto. Pídele al negocio su enlace para agendar."); return; }
    _slug = slug;
    return cargarAgendaPublica(slug);
}

async function cargarAgendaPublica(slug) {
    $("btn-recuperar").disabled = true;
    const pendiente = typeof _pendiente === "function" && _pendiente();
    try {
        _negocio = await apiPublica(`/publico/${slug}`);
    } catch (e) {
        if (pendiente && !e.status) {
            _avisoIntento(_avisoPendiente, true);
            mostrarVista("vista-agendar", false);
            return;
        }
        if (e.status === 404 && _leerCitas(slug).length) {
            document.querySelector('#vista-mis-citas [data-accion="volver-agendar"]').classList.add("oculto");
            return abrirMisCitas();
        }
        mostrarError(e.message === "Negocio no encontrado"
            ? "No encontramos este negocio. Revisa el enlace o pídele uno nuevo."
            : e.message, e.message !== "Negocio no encontrado");
        return;
    } finally {
        $("btn-recuperar").disabled = false;
    }
    aplicarApariencia(_negocio);
    _pintarServicios();
    mostrarVista("vista-agendar", false);
    actualizarBotonMisCitas();
    if (pendiente) await _tramitarReserva(pendiente);
    sincronizarMisCitas(); // depura vencidas al cargar, sin esperar a que el cliente abra la lista
}

// ───────── Paso 1: servicio ─────────
function _pintarServicios() {
    actualizarResumenReserva("servicio");
    if (!_negocio.servicios.length) {
        $("lista-servicios").innerHTML = '<p class="suave">Este negocio todavía no tiene servicios disponibles para agendar.</p>';
        return;
    }
    $("lista-servicios").innerHTML = _negocio.servicios.map(s => {
        const opciones = s.variantes && s.variantes.length
            ? s.variantes.map(v => `
                <button type="button" class="opcion" data-accion="elegir-servicio" data-id="${v.id}" data-raiz="${s.id}">
                    <span><strong>${esc(v.nombre)}</strong><small>${v.duracion_min} min</small></span>
                    <span class="precio">${_dinero(v.precio)}</span>
                </button>`).join("")
            : `
                <button type="button" class="opcion" data-accion="elegir-servicio" data-id="${s.id}" data-raiz="${s.id}">
                    <span><strong>${esc(s.nombre)}</strong><small>${s.duracion_min} min</small></span>
                    <span class="precio">${_dinero(s.precio)}</span>
                </button>`;
        return s.variantes?.length ? `<div class="grupo-servicio">
            <h4>${esc(s.nombre)}</h4>
            <div class="opciones">${opciones}</div>
        </div>` : opciones;
    }).join("");
}

function _limpiarCotizacionPublica() {
    ++_cotizacionReq;
    ++_horasReq;
    _sel.prestador = _sel.fecha = _sel.hora = null;
    _sel.servicioCotizado = _sel.prestadorCotizado = null;
    _sel.extrasCotizados = null;
    _sel.cotizacionToken = _sel.precioTotal = _sel.duracionTotal = null;
    $("estado-cotizacion").textContent = "";
    _ocultarPasos("paso-dia", "paso-hora", "paso-datos");
}

function volverAServicios() {
    _limpiarCotizacionPublica();
    _sel.servicio = _sel.servicioRaiz = null;
    _sel.extrasIds = [];
    _ocultarPasos("paso-prestador");
    _pintarServicios();
    $("paso-servicio")?.querySelector?.("h3[tabindex]")?.focus({ preventScroll: true });
}

function elegirServicio(id, boton, raizId) {
    _marcar("lista-servicios", boton);
    const raiz = _negocio.servicios.find(s => s.id === raizId) || _negocio.servicios.find(s => s.id === id);
    const extras = (raiz && raiz.extras) || [];
    _limpiarCotizacionPublica();
    _ocultarPasos("paso-prestador");
    _sel.servicio = id;
    _sel.servicioRaiz = raizId || id;
    _sel.extrasIds = [];

    if (!extras.length) {
        _continuarServicio();
        return;
    }
    actualizarResumenReserva("servicio");
    $("lista-servicios").innerHTML = `
        <div class="grupo-servicio grupo-extras">
            <h4>Extras para ${esc(servicioElegido()?.nombre)}</h4>
            ${extras.map(e => `
                <label class="opcion opcion-extra">
                    <span><strong>${esc(e.nombre)}</strong><small>+${e.duracion_min} min</small></span>
                    <span><span class="precio">+${_dinero(e.precio)}</span>
                    <input type="checkbox" class="extra-seleccionado" value="${e.id}" aria-label="Agregar ${esc(e.nombre)}"></span>
                </label>`).join("")}
            <p id="extras-error" class="error" role="alert"></p>
            <button type="button" class="boton" data-accion="continuar-servicio">Continuar</button>
            <button type="button" class="boton-texto" data-accion="volver-servicios">Volver a servicios</button>
        </div>`;
}

function _continuarServicio() {
    const extras = [...document.querySelectorAll(".extra-seleccionado:checked")].map(e => Number(e.value));
    _limpiarCotizacionPublica();
    _ocultarPasos("paso-prestador");
    const error = $("extras-error");
    if (error) error.textContent = extras.length > MAX_EXTRAS_PUBLICOS ? "Puedes elegir hasta 20 extras." : "";
    if (extras.length > MAX_EXTRAS_PUBLICOS) return;
    _sel.extrasIds = extras;
    const quienes = _negocio.prestadores.filter(p =>
        p.servicio_ids.includes(_sel.servicio) || p.servicio_ids.includes(_sel.servicioRaiz));
    if (!quienes.length) {
        $("lista-prestadores").innerHTML = '<p class="suave">Por ahora nadie atiende este servicio. Elige otro o escribe al negocio por WhatsApp.</p>';
        _revelar("paso-prestador");
        return;
    }
    $("lista-prestadores").innerHTML = quienes.map(p => `
        <button type="button" class="opcion" aria-pressed="false" data-accion="elegir-prestador" data-id="${p.id}">
            <span><strong>${esc(p.nombre)}</strong></span>
        </button>`).join("");
    _revelar("paso-prestador");
    if (quienes.length === 1) elegirPrestador(quienes[0].id, $("lista-prestadores").firstElementChild);
}

// ───────── Paso 2: prestador ─────────
async function elegirPrestador(id, boton, renovar = false) {
    _marcar("lista-prestadores", boton);
    _limpiarCotizacionPublica();
    const peticion = _cotizacionReq;
    _sel.prestador = id;
    actualizarResumenReserva("prestador");
    $("estado-cotizacion").textContent = "Calculando precio y duración…";
    try {
        const cotizacion = await apiPublica(`/publico/${_slug}/cotizar`, "POST", {
            prestador_id: id, servicio_id: _sel.servicio, extras_ids: _sel.extrasIds
        });
        if (peticion !== _cotizacionReq) return;
        if (!cotizacion.cotizacion_token) throw new Error("No se pudo verificar el precio. Intenta de nuevo.");
        _sel.cotizacionToken = cotizacion.cotizacion_token;
        _sel.precioTotal = cotizacion.precio;
        _sel.duracionTotal = cotizacion.duracion_min;
        _sel.servicioCotizado = cotizacion.servicio;
        _sel.prestadorCotizado = cotizacion.prestador;
        _sel.extrasCotizados = cotizacion.extras;
    } catch (e) {
        if (peticion === _cotizacionReq) $("estado-cotizacion").textContent = e.message;
        return;
    }
    $("estado-cotizacion").textContent = renovar
        ? `Total actualizado a ${_dinero(_sel.precioTotal)} · ${_sel.duracionTotal} min. Elige día y hora y vuelve a confirmar.`
        : "";
    _pintarDias("tira-dias", "elegirDia");
    _revelar("paso-dia");
    if (renovar) $("estado-cotizacion").scrollIntoView?.({ block: "center" });
}

function renovarCotizacionPublica() {
    return elegirPrestador(_sel.prestador, $("lista-prestadores").querySelector(".sel"), true);
}

// ───────── Paso 3: día ─────────
// Días de la semana (0 = lunes) que trabaja quien se eligió; null si no se sabe y no se apaga ninguno.
function _diasQueTrabaja(idTira) {
    const lista = (_negocio && _negocio.prestadores) || [];
    const id = idTira === "tira-dias" ? _sel.prestador : _cita?.prestador_id;
    if (id == null) return null;   // Sin referencia, la API resolverá la disponibilidad.
    const p = lista.find(x => x.id === id);
    return p && p.dias && p.dias.length ? p.dias : null;
}

function actualizarFlechasFechas(idTira) {
    const tira = $(idTira);
    if (!tira || !tira.clientWidth) return;
    const anterior = document.querySelector(`[data-tira="${idTira}"][data-direccion="-1"]`);
    const siguiente = document.querySelector(`[data-tira="${idTira}"][data-direccion="1"]`);
    if (anterior) anterior.disabled = tira.scrollLeft <= 1;
    if (siguiente) siguiente.disabled = tira.scrollLeft + tira.clientWidth >= tira.scrollWidth - 1;
}

function desplazarFechas(idTira, direccion) {
    if (!["tira-dias", "rep-tira-dias"].includes(idTira) || ![-1, 1].includes(direccion)) return;
    const tira = $(idTira);
    const dia = tira.querySelector(".dia");
    if (!dia) return;
    const distancia = Math.max(dia.offsetWidth, tira.clientWidth - dia.offsetWidth);
    tira.scrollBy({
        left: direccion * distancia,
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
    });
}

function _pintarDias(idTira, funcion) {
    const hoy = hoyMX();
    const trabaja = _diasQueTrabaja(idTira);
    const tira = $(idTira);
    tira.innerHTML = Array.from({ length: DIAS_A_MOSTRAR }, (_, i) => {
        const f = sumarDias(hoy, i);
        const d = new Date(f + "T12:00:00Z");
        const nombre = d.toLocaleDateString("es-MX", { weekday: "short", timeZone: "UTC" }).replace(".", "");
        const mes = d.toLocaleDateString("es-MX", { month: "short", timeZone: "UTC" }).replace(".", "");
        const cerrado = trabaja && !trabaja.includes((d.getUTCDay() + 6) % 7);
        return `<button type="button" class="dia" aria-pressed="false" ${cerrado ? "disabled" : ""}
                    aria-label="${esc(fechaLarga(f))}${cerrado ? " (no se trabaja)" : ""}"
                    data-accion="${funcion}" data-fecha="${f}"><small>${i === 0 ? "hoy" : nombre}</small><b>${d.getUTCDate()}</b><small>${mes}</small></button>`;
    }).join("");
    tira.scrollLeft = 0;
    actualizarFlechasFechas(idTira);
}

async function _traerHoras(fecha) {
    const params = new URLSearchParams({prestador_id: _sel.prestador, servicio_id: _sel.servicio, fecha});
    if (_sel.cotizacionToken) params.set("cotizacion", _sel.cotizacionToken);
    return apiPublica(`/publico/${_slug}/horas_libres?${params}`);
}

function _htmlHoras({ horas = [], ocupadas = [] }, funcion) {   // recibe la respuesta de horas_libres
    const aviso = horas.length ? "" : '<p class="sin-horas">No hay horas libres ese día. Elige otra fecha.</p>';
    const leyenda = ocupadas.length ? '<p class="leyenda-horas"><span>Libre</span><span>Ocupado</span></p>' : "";
    return aviso + leyenda + [...horas, ...ocupadas].sort().map(h => ocupadas.includes(h)
        ? `<button type="button" class="hora ocupada" disabled aria-label="${hora12(h)} ocupada">${hora12(h)}</button>`
        : `<button type="button" class="hora" aria-pressed="false" data-accion="${funcion}" data-hora="${h}">${hora12(h)}</button>`).join("");
}

async function elegirDia(fecha, boton) {
    _marcar("tira-dias", boton);
    _sel.fecha = fecha;
    _sel.hora = null;
    _ocultarPasos("paso-datos");
    const peticion = ++_horasReq;
    $("lista-horas").innerHTML = '<p class="sin-horas">Buscando horas libres…</p>';
    _revelar("paso-hora");
    try {
        const horas = await _traerHoras(fecha);
        if (peticion !== _horasReq) return;
        $("lista-horas").innerHTML = _htmlHoras(horas, "elegirHora");
    } catch (e) {
        if (peticion !== _horasReq) return;
        if (/cotizaci[oó]n|vuelve a cotizar/i.test(e.message)) {
            return renovarCotizacionPublica();
        }
        $("lista-horas").innerHTML = `<p class="sin-horas">${esc(e.message)}</p>`;
    }
}

// ───────── Paso 4: hora ─────────
function elegirHora(hhmm, boton) {
    _marcar("lista-horas", boton);
    _sel.hora = hhmm;
    if (typeof prepararDatos === "function") prepararDatos();   // paso 5: cita-confirmar.js
}

// Espera a que carguen todos los scripts de la página (cita-confirmar.js y cita-mi-cita.js)
document.addEventListener("DOMContentLoaded", iniciarPagina);
// Un enlace del mismo negocio puede cambiar solo el fragmento, sin cargar otra página.
window.addEventListener("hashchange", evento => {
    if ([evento.oldURL, evento.newURL].some(url => new URLSearchParams(new URL(url).hash.slice(1)).has("t"))) {
        window.location.reload();
    }
});