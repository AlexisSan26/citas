from pathlib import Path
import re


def test_cita_html_no_tiene_manejadores_inline_y_declara_acciones_delegadas():
    raiz = Path(__file__).resolve().parents[1]
    html = (raiz / "web" / "cita.html").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "cita-eventos.js").read_text(encoding="utf-8")

    assert not re.search(r"\son[a-z]+\s*=", html, flags=re.IGNORECASE)
    acciones_html = set(re.findall(r'data-accion="([^"]+)"', html))
    esperadas = {
        "reintentar",
        "mis-citas",
        "confirmar",
        "recuperar-reserva",
        "volver-agendar",
        "copiar-enlace",
        "agendar-otra",
        "abrir-reprogramar",
        "cancelar-cita",
        "confirmar-reprogramar",
        "desplazar-fechas",
    }

    assert acciones_html == esperadas
    for accion in esperadas:
        assert f'"{accion}":' in eventos


def test_cita_js_no_genera_manejadores_inline_y_usa_acciones_delegadas():
    raiz = Path(__file__).resolve().parents[1]
    cita = (raiz / "web" / "js" / "cita.js").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "cita-eventos.js").read_text(encoding="utf-8")

    assert not re.search(r"\bonclick\s*=", cita, flags=re.IGNORECASE)
    acciones = {
        "elegir-servicio",
        "elegir-prestador",
        "continuar-servicio",
        "volver-servicios",
        "elegirDia",
        "elegirHora",
    }
    for accion in acciones:
        assert f'"{accion}"' in cita
        assert f'"{accion}"' in eventos

    assert '"elegirDiaRep"' in eventos
    assert '"elegirHoraRep"' in eventos



def test_agendar_js_no_genera_manejadores_inline_y_usa_delegacion():
    raiz = Path(__file__).resolve().parents[1]
    agendar = (raiz / "web" / "js" / "agendar.js").read_text(encoding="utf-8")

    assert not re.search(r"\bonclick\s*=", agendar, flags=re.IGNORECASE)
    assert 'document.addEventListener("click"' in agendar
    for accion in (
        "elegir-servicio-cita",
        "elegir-prestador-cita",
        "elegir-hora-cita",
    ):
        assert 'data-accion="${accion}"' in agendar
        assert f'case "{accion}"' in agendar



def test_registro_js_no_asigna_manejadores_de_evento_como_propiedades():
    raiz = Path(__file__).resolve().parents[1]
    registro = (raiz / "web" / "js" / "registro.js").read_text(encoding="utf-8")

    assert not re.search(r"\.on(?:input|submit)\s*=|onclick\s*=", registro, flags=re.IGNORECASE)
    assert 'addEventListener("input"' in registro
    assert 'addEventListener("submit"' in registro
    assert 'data-accion="cancelar-registro"' in registro



def test_panel_delega_eventos_de_sesion_y_navegacion():
    raiz = Path(__file__).resolve().parents[1]
    panel = (raiz / "web" / "panel.html").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "panel-eventos.js").read_text(encoding="utf-8")

    assert 'data-panel-submit="login"' in panel
    assert 'data-panel-click="ir-agenda"' in panel
    assert 'data-panel-click="cerrar-sesion"' in panel
    assert 'data-panel-click="toggle-menu"' in panel
    assert 'js/panel-eventos.js' in panel
    assert 'document.addEventListener("click"' in eventos
    assert 'document.addEventListener("submit"' in eventos
    assert 'case "ir-agenda": irA("agenda"); break;' in eventos
    assert 'case "nueva-cita-nav":' in eventos
    assert 'iniciarSesion(event);' in eventos
    for manejador in (
        'onsubmit="iniciarSesion(event)"',
        'onclick="cerrarSesion()"',
        'onclick="toggleMenu()"',
        "onclick=\"irA('agenda')\"",
    ):
        assert manejador not in panel



def test_panel_delega_eventos_de_agenda_y_bloqueos():
    raiz = Path(__file__).resolve().parents[1]
    panel = (raiz / "web" / "panel.html").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "panel-eventos.js").read_text(encoding="utf-8")

    for atributo in (
        'data-panel-click="dia-anterior"',
        'data-panel-click="dia-siguiente"',
        'data-panel-click="hoy-agenda"',
        'data-panel-click="recordatorios-hoy"',
        'data-panel-click="crear-bloqueo"',
        'data-panel-change="cargar-agenda"',
        'data-panel-change="cargar-horarios"',
        'data-panel-input="resumen-bloqueo"',
    ):
        assert atributo in panel

    assert 'document.addEventListener("change"' in eventos
    assert 'document.addEventListener("input"' in eventos
    assert 'case "dia-anterior": moverDiaAgenda(-1); break;' in eventos
    assert 'case "bloqueo-varios": elegirTipoBloqueo("varios"); break;' in eventos
    assert 'if (event.target.closest(\'[data-panel-input="resumen-bloqueo"]\'))' in eventos

    for manejador in (
        'onclick="moverDiaAgenda(-1)"',
        'onclick="moverDiaAgenda(1)"',
        'onchange="cargarAgenda()"',
        'onchange="cargarHorarios()"',
        'oninput="pintarResumenBloqueo()"',
        'onclick="crearBloqueo()"',
    ):
        assert manejador not in panel



def test_panel_html_no_conserva_manejadores_inline():
    raiz = Path(__file__).resolve().parents[1]
    panel = (raiz / "web" / "panel.html").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "panel-eventos.js").read_text(encoding="utf-8")

    assert not re.search(r"\son(?:click|change|input|submit)\s*=", panel, flags=re.IGNORECASE)
    for accion in (
        "seleccionar-enlace",
        "copiar-enlace",
        "descargar-qr",
        "apariencia-datos",
        "plantilla-moderna",
        "subir-logo",
        "subir-portada",
        "guardar-servicio",
        "guardar-variante",
        "guardar-extra",
        "guardar-prestador",
        "elegir-dia-cita",
        "guardar-cita",
        "guardar-password",
    ):
        assert accion in panel or accion in eventos
    assert 'case "subir-logo": subirImagen("logo", control); break;' in eventos
    assert 'case "elegir-dia-cita": elegirDiaCita(control.value); break;' in eventos



def test_superadmin_html_no_conserva_manejadores_inline():
    raiz = Path(__file__).resolve().parents[1]
    admin = (raiz / "web" / "admin.html").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "admin-eventos.js").read_text(encoding="utf-8")

    assert not re.search(r"\son(?:click|change|input|submit)\s*=", admin, flags=re.IGNORECASE)
    assert 'js/admin-eventos.js' in admin
    assert 'document.addEventListener("click"' in eventos
    assert 'document.addEventListener("submit"' in eventos
    assert 'document.addEventListener("input"' in eventos
    for accion in (
        "login",
        "guardar-alta",
        "guardar-factor",
        "guardar-servicio",
        "guardar-prestador",
    ):
        assert f'data-admin-submit="{accion}"' in admin
    assert 'case "slug-editado":' in eventos
    assert '_slugEditado = true;' in eventos



def test_superadmin_no_genera_onclick_dinamicos():
    raiz = Path(__file__).resolve().parents[1]
    admin = (raiz / "web" / "js" / "admin.js").read_text(encoding="utf-8")
    catalogo = (raiz / "web" / "js" / "admin-catalogo.js").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "admin-eventos.js").read_text(encoding="utf-8")

    assert not re.search(r"\bonclick\s*=", admin + catalogo, flags=re.IGNORECASE)
    assert 'data-admin-action="abrir-catalogo"' in admin
    assert 'data-admin-action="${tipo}"' in catalogo
    assert 'data-admin-action="abrir-horario"' in catalogo
    for accion, funcion in (
        ("abrir-catalogo", "abrirCatalogo"),
        ("abrir-vence", "abrirVence"),
        ("editar-servicio", "editarServicio"),
        ("editar-prestador", "editarPrestador"),
        ("abrir-horario", "abrirHorario"),
    ):
        assert f'case "{accion}": {funcion}(id); break;' in eventos
    assert 'case "cambiar-activo": cambiarActivo(id, control); break;' in eventos
    assert 'case "renovar-invitacion": renovarInvitacion(id, control); break;' in eventos



def test_panel_js_delega_todas_las_acciones_dinamicas_y_no_genera_eventos_inline():
    raiz = Path(__file__).resolve().parents[1]
    rutas = (
        "agenda.js",
        "calendario-panel.js",
        "auth.js",
        "bloqueos.js",
        "horarios.js",
        "prestadores.js",
        "recordatorios.js",
        "servicios.js",
        "telefonos.js",
    )
    fuentes = {
        nombre: (raiz / "web" / "js" / nombre).read_text(encoding="utf-8")
        for nombre in rutas
    }
    eventos = (raiz / "web" / "js" / "panel-eventos.js").read_text(encoding="utf-8")
    combinados = "\n".join(fuentes.values())

    assert not re.search(r"\bon(?:click|change|input|submit)\s*=", combinados, flags=re.IGNORECASE)

    acciones = set(re.findall(r'data-panel-action="([^"]+)"', combinados))
    for accion in acciones:
        assert f'case "{accion}"' in eventos

    assert 'data-panel-change="horario-turno"' in fuentes["horarios.js"]
    assert 'case "horario-turno":' in eventos
    assert 'data-panel-action="agenda-ir-dia"' in fuentes["calendario-panel.js"]
    assert 'data-panel-action="agenda-reservar-hora"' in fuentes["calendario-panel.js"]
    assert 'data-accion="elegirDiaCita" data-fecha="' in fuentes["agenda.js"]


def test_panel_reintentos_de_lista_usan_acciones_permitidas():
    raiz = Path(__file__).resolve().parents[1]
    auth = (raiz / "web" / "js" / "auth.js").read_text(encoding="utf-8")
    eventos = (raiz / "web" / "js" / "panel-eventos.js").read_text(encoding="utf-8")

    assert 'data-panel-action="reintentar-lista"' in auth
    for lista, funcion in (
        ("agenda", "cargarAgenda"),
        ("prestadores", "cargarPrestadores"),
        ("recordatorios", "cargarRecordatorios"),
        ("servicios", "cargarServicios"),
        ("telefonos", "abrirTelefonos"),
    ):
        assert f'data-lista="{lista}"' in auth or f'control.dataset.lista === "{lista}"' in eventos
        assert funcion in eventos


def test_html_publico_no_contiene_estilos_inline():
    raiz = Path(__file__).resolve().parents[1]
    web = raiz / "web"

    for nombre in ("index.html", "privacidad.html", "panel.html", "admin.html", "cita.html"):
        html = (web / nombre).read_text(encoding="utf-8")
        assert not re.search(r"<style\b", html, flags=re.IGNORECASE), nombre
        assert not re.search(r"\sstyle\s*=", html, flags=re.IGNORECASE), nombre
        assert not re.search(r"<script\b(?![^>]*\bsrc=)[^>]*>", html, flags=re.IGNORECASE), nombre

    assert 'href="/css/landing.css"' in (web / "index.html").read_text(encoding="utf-8")
    assert 'href="/css/privacidad.css"' in (web / "privacidad.html").read_text(encoding="utf-8")


def test_frontend_no_genera_atributos_style_en_html_dinamico():
    raiz = Path(__file__).resolve().parents[1]
    js = raiz / "web" / "js"
    for archivo in js.glob("*.js"):
        contenido = archivo.read_text(encoding="utf-8")
        assert not re.search(r'\bstyle\s*=\s*["\']', contenido, flags=re.IGNORECASE), archivo.name

    confirmar = (js / "cita-confirmar.js").read_text(encoding="utf-8")
    cita_css = (raiz / "web" / "css" / "cita.css").read_text(encoding="utf-8")
    assert 'class="error error-horas"' in confirmar
    assert ".error-horas { grid-column: 1 / -1; }" in cita_css


def test_modales_no_manipulan_el_atributo_style_desde_javascript():
    raiz = Path(__file__).resolve().parents[1]
    web = raiz / "web"
    auth = (web / "js" / "auth.js").read_text(encoding="utf-8")
    admin = (web / "js" / "admin.js").read_text(encoding="utf-8")
    agenda = (web / "js" / "agenda.js").read_text(encoding="utf-8")
    css = (web / "css" / "panel.css").read_text(encoding="utf-8")

    assert 'classList.add("abierto")' in auth
    assert 'classList.remove("abierto")' in auth
    assert 'classList.add("abierto")' in admin
    assert 'classList.remove("abierto")' in admin
    assert 'classList.contains("abierto")' in agenda
    assert ".modal-fondo.abierto { display: flex; }" in css
    assert ".style.display" not in auth + admin + agenda



def test_pages_functions_aplican_cabeceras_base_solo_a_html():
    raiz = Path(__file__).resolve().parents[1]
    helper = (raiz / "functions" / "_security-headers.js").read_text(encoding="utf-8")
    publico = (raiz / "functions" / "[slug].js").read_text(encoding="utf-8")
    panel = (raiz / "functions" / "negocio" / "[[slug]].js").read_text(encoding="utf-8")

    assert "text" + chr(92) + "/html" in helper
    assert 'new Response(respuesta.body, respuesta)' in helper
    for cabecera, valor in (
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("X-Frame-Options", "SAMEORIGIN"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ):
        assert f'headers.set("{cabecera}", "{valor}")' in helper

    assert 'import { protegerRespuestaHtml } from "./_security-headers.js";' in publico
    assert 'import { protegerRespuestaHtml } from "../_security-headers.js";' in panel
    assert publico.count("return protegerRespuestaHtml(respuesta, true);") == 2
    assert "return protegerRespuestaHtml(respuesta, true);" in panel
    manifiesto = (raiz / "functions" / "[slug]" / "manifest.webmanifest.js").read_text(encoding="utf-8")
    assert "application/manifest+json" in manifiesto and "protegerRespuestaHtml" not in manifiesto
    for linea in (raiz / "web" / "_headers").read_text().splitlines():
        if linea.strip().startswith("Content-Security-Policy"):
            nombre, valor = linea.strip().split(": ", 1)
            assert f'headers.set("{nombre}", "{valor}")' in helper
    assert "Content-Security-Policy-Report-Only" in helper and "frame-ancestors 'self'" in helper
    assert 'headers.set("Strict-Transport-Security", "max-age=300")' in helper
    assert "Strict-Transport-Security: max-age=300" in (raiz / "web" / "_headers").read_text()


def test_imagenes_publicas_restringen_host_y_endpoint_propio():
    raiz = Path(__file__).resolve().parents[1]
    cita = (raiz / "web" / "js" / "cita.js").read_text(encoding="utf-8")
    social = (raiz / "functions" / "[slug].js").read_text(encoding="utf-8")

    inicio = cita.index("function _urlImagen")
    fin = cita.index("function aplicarApariencia", inicio)
    validador_frontend = cita[inicio:fin]
    inicio = social.index("function urlImagenNegocio")
    fin = social.index("async function conVistaPrevia", inicio)
    validador_social = social[inicio:fin]

    for validador in (validador_frontend, validador_social):
        assert "new URL(" in validador
        assert "imagen.origin !==" in validador
        assert "imagen.protocol !==" in validador
        assert "imagen.username" in validador
        assert "imagen.password" in validador
        assert "imagen.hash" in validador
        assert "publico" in validador
        assert "(logo|portada)" in validador
        assert "return null" in validador

    assert 'url.startsWith("https://") ? url : null' not in validador_frontend
    assert 'imagen.startsWith("/") ? api + imagen : imagen' not in social
    assert 'urlImagenNegocio(negocio.logo_url, api)' in social
    assert 'urlImagenNegocio(negocio.portada_url, api)' in social
    assert '"og:image": imagen ||' in social


def test_panel_recursos_fijos_locales_verificados():
    from hashlib import sha256

    web = Path(__file__).resolve().parents[1] / "web"
    html = (web / "panel.html").read_text(encoding="utf8")
    assert re.findall(r'<script src="(https?://[^"]+)"', html) == ["https://accounts.google.com/gsi/client"]
    for archivo, huella in {
        "coloris-0.25.0/coloris.min.js": "383e42d95fb797b54588e056103bfd93d63fa4005e0104164fd487c93b5676af",
        "coloris-0.25.0/coloris.min.css": "b5e003381340500620df07a09b982abbfe1a848f9ca7efc4f3b3d91f89b9d83d",
        "qrcodejs-1.0.0/qrcode.min.js": "c541ef06327885a8415bca8df6071e14189b4855336def4f36db54bde8484f36",
    }.items():
        if archivo.endswith(".js"):
            assert f'"vendor/{archivo}"' not in html
            assert f'"vendor/{archivo}"' in (web / "js/api.js").read_text(encoding="utf8")
        else:
            assert f'"vendor/{archivo}"' in html
        assert sha256((web / "vendor" / archivo).read_bytes()).hexdigest() == huella
