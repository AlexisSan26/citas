"""Prueba de navegador opcional. Los recursos y las respuestas se interceptan en memoria."""
import argparse
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
SITIO = "http://localhost:5500"
API = "127.0.0.1:8000"
ICONOS_URL = "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css"
BOOTSTRAP_URL = "https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"
TOKEN = "a" * 32
JWT_DUENO = "x.eyJyb2wiOiJkdWVubyIsImlkX3VzdWFyaW8iOjEsImlkX25lZ29jaW8iOjd9.x"
JWT_RENOVADO = JWT_DUENO[:-1] + "y"
VARIANTE = {"id": 2, "padre_id": 1, "nombre": "Corte largo", "precio": 120, "duracion_min": 30, "activo": True}
EXTRA = {"id": 8, "servicio_id": 1, "nombre": "Peinado", "precio": 25, "duracion_min": 15, "activo": True}
RAIZ = {"id": 1, "padre_id": None, "nombre": "Corte", "precio": 100, "duracion_min": 30, "activo": True}
PERSONA = {"id": 4, "nombre": "Sofía", "activo": True, "servicio_ids": [1], "dias": list(range(7))}
COTIZACION = "cotizacion-sintetica"


def servir_css(route, bootstrap_css):
    path = bootstrap_css if route.request.url == BOOTSTRAP_URL else Path(
        os.getenv("TEST_ICONS_CSS", "/tmp/agenda-icons.min.css"))
    if not path.is_file():
        return route.abort()
    return route.fulfill(path=path, content_type="text/css", headers={"Access-Control-Allow-Origin": "*"})


def cabeceras_csp():
    # Sustituir el host de la API y recoger informes solo en Chromium local.
    return {nombre: valor.replace("https://agenda-ya-api-epsh.onrender.com", f"http://{API}")
                         .replace("report-to csp", "report-uri /__csp")
            for nombre, valor in (l.strip().split(": ", 1) for l in (WEB / "_headers").read_text().splitlines()
                                  if l.strip().startswith("Content-Security-Policy"))}


def verificar_contraste(texto):
    relacion = texto.evaluate(r"""el => {
        const luminancia = color => {
            const rgb = color.match(/\d+/g).slice(0, 3).map(n => n / 255)
                .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
            return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
        };
        let fondo = el;
        while (getComputedStyle(fondo).backgroundColor === "rgba(0, 0, 0, 0)") fondo = fondo.parentElement;
        const a = luminancia(getComputedStyle(el).color);
        const b = luminancia(getComputedStyle(fondo).backgroundColor);
        return (Math.max(a,b) + .05) / (Math.min(a,b) + .05);
    }""")
    expect(texto).to_have_css("opacity", "1")
    assert relacion >= 4.5, relacion


def verificar_error_acceso(page):
    for campo, nombre in (("login-email", "Correo"), ("login-pass", "Contraseña")):
        expect(page.locator(f'label[for="{campo}"]')).to_be_visible()
        expect(page.locator("#" + campo)).to_have_accessible_name(nombre)
        expect(page.locator("#" + campo)).to_have_attribute("aria-describedby", "login-msg")
    aviso = page.locator("#login-msg")
    expect(aviso).to_have_role("alert")
    aviso.evaluate("""el => {
        window.avisosLogin = [];
        new MutationObserver(() => {
            if (el.textContent) window.avisosLogin.push(el.textContent);
        }).observe(el, {childList: true});
    }""")
    page.locator("#login-email").fill("error@example.org")
    page.locator("#login-pass").fill("prueba-local")
    page.locator("#btn-login").click()
    expect(aviso).to_contain_text("incorrect")
    assert page.evaluate("window.avisosLogin") == [aviso.inner_text()]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")



def probar_catalogo_fluido(page):
    # Retrasar y luego rechazar el GET posterior a una escritura confirmada.
    page.evaluate("""() => {
        window.apiOriginal = api;
        window.catalogo = {};
        for (const recurso of ['servicios', 'prestadores']) {
            catalogo[recurso] = Array.from({length: 16}, (_, i) => ({
                id: i+1, nombre: 'Registro ' + String(i+1).padStart(2, '0'), activo:true,
                precio: 200, duracion_min: 30, servicio_ids: [1]
            }));
        }
        sesionCachePanel.datos.clear();
        api = async (ruta, metodo, datos) => {
            const [, , recurso, id] = ruta.split('/');
            if (!catalogo[recurso]) return apiOriginal(ruta, metodo, datos);
            if (metodo === 'PUT') {
                Object.assign(catalogo[recurso].find(r => r.id === Number(id)), datos);
                window.pausar = true;
                return {};
            }
            if (id === 'extras') return [];
            if (window.pausar) {
                window.pausar = false;
                await new Promise((ok, error) => window.fallar = () => error(Error('Sin red')));
            }
            return structuredClone(catalogo[recurso]);
        };
    }""")
    for nombre, accion in (("servicios", "servicio-alternar"), ("prestadores", "prestador-alternar")):
        page.evaluate("nombre => irA(nombre)", nombre)
        lista = page.locator("#" + nombre + "-lista")
        expect(lista.locator(".tarjeta")).to_have_count(16)
        boton = lista.locator(f'[data-panel-action="{accion}"][data-id="7"]')
        boton.scroll_into_view_if_needed()
        lista.evaluate("""el => {
            window.otraTarjeta = el.querySelector('[data-catalogo-id="8"]');
            window.inicio = scrollY;
            window.fallar = null;
            window.parpadeo = false;
            window.observador = new MutationObserver(cambios => {
                for (const cambio of cambios) for (const nodo of cambio.addedNodes)
                    if (nodo.textContent.includes('Cargando')) window.parpadeo = true;
            });
            observador.observe(el, {childList:true, subtree:true});
        }""")
        boton.click()
        if nombre == "prestadores":
            page.locator("dialog.decision .decision-accion").click()
        page.wait_for_function("!!window.fallar")
        expect(boton).to_have_text("Activar")
        assert page.evaluate("otraTarjeta.isConnected && scrollY === inicio")
        page.evaluate("fallar()")
        reintentar = lista.get_by_role("button", name="Reintentar")
        expect(reintentar).to_be_visible()
        expect(lista.locator(".tarjeta")).to_have_count(16)
        reintentar.click()
        expect(reintentar).to_have_count(0)
        expect(boton).to_have_text("Activar")
        assert page.evaluate("observador.disconnect(); !parpadeo && otraTarjeta.isConnected")
    page.evaluate("api = apiOriginal; sesionCachePanel.datos.clear()")


def probar_recorrido(browser, viewport, tactil, bootstrap_css):
    ctx = browser.new_context(viewport=viewport, is_mobile=tactil, has_touch=tactil,
                              service_workers="block", reduced_motion="reduce", locale="es-MX",
                              timezone_id="America/Mexico_City")
    page = ctx.new_page()
    page.set_default_timeout(5000)
    page.clock.set_fixed_time(datetime(2032, 2, 10, 15, tzinfo=timezone.utc))
    errores = []
    page.on("pageerror", lambda error: errores.append(str(error)))
    cita = {}
    estado = {"apariencia": {"nombre": "Estudio Norte", "slug": "salon", "mensaje_bienvenida": "Hola"},
              "horarios": [{"dia_semana": 1, "hora_inicio": "09:00", "hora_fin": "20:00"}],
              "servicio": dict(RAIZ), "sesion_expirada": False, "guardado_falla": False, "peticiones_yo": 0}
    escrituras = []

    infracciones = []

    def atender(route):
        r = route.request
        u = urlsplit(r.url)
        if u.netloc == "localhost:5500":
            if u.path == "/__csp":
                infracciones.append(r.post_data_json["csp-report"]["effective-directive"])
                return route.fulfill(status=204)
            archivo = (WEB / u.path.lstrip("/")).resolve()
            if archivo.is_file() and archivo.is_relative_to(WEB):
                if archivo.suffix == ".html":
                    return route.fulfill(path=archivo, headers=cabeceras_csp())
                return route.fulfill(path=archivo)
            return route.abort()
        if r.url == "https://accounts.google.com/gsi/client":
            return route.fulfill(content_type="application/javascript", body="""
                window.google = {accounts: {id: {
                    initialize({callback}) { this.continuar = callback; },
                    renderButton(el) {
                        if (!el.getClientRects().length) throw Error("Google se intentó dibujar con el login oculto");
                        const boton = document.createElement("button");
                        boton.textContent = "Google simulado";
                        boton.onclick = () => this.continuar({credential: "identidad-simulada"});
                        el.append(boton);
                    }
                }}};
            """)
        if r.url in (BOOTSTRAP_URL, ICONOS_URL):
            return servir_css(route, bootstrap_css)
        if u.netloc != API:
            return route.abort()
        headers = {"Access-Control-Allow-Origin": SITIO, "Access-Control-Allow-Methods": "GET, POST, PUT",
                   "Access-Control-Allow-Headers": "Content-Type, Authorization"}
        if r.method == "OPTIONS":
            return route.fulfill(status=204, headers=headers)
        carga = r.post_data_json if r.post_data else None
        ruta = u.path
        if ruta == "/publico/salon":
            datos = {"nombre": "Estudio Norte", "plantilla": "clasica", "color_principal": "#285bc9",
                     "color_fondo": "#f6f8fc", "servicios": [dict(RAIZ, variantes=[VARIANTE], extras=[EXTRA])],
                     "prestadores": [PERSONA]}
        elif ruta == "/publico/salon/cotizar":
            assert carga == {"prestador_id": 4, "servicio_id": 2, "extras_ids": [8]}
            datos = {"cotizacion_token": COTIZACION, "precio": 145, "duracion_min": 45, "extras": [EXTRA]}
        elif ruta.endswith("/horas_libres"):
            if estado.get("fallo_horas"):
                return route.fulfill(status=503, json={"detail": "Temporal"}, headers=headers)
            if ruta.startswith("/publico/"):
                assert parse_qs(u.query)["cotizacion"] == [COTIZACION]
            datos = {"horas": ["10:30", "11:30"], "ocupadas": ["10:00"], "duracion_min": 45}
        elif ruta == "/publico/salon/agendar":
            assert carga["cotizacion_token"] == COTIZACION and carga["hora"] == "10:30"
            cita.update(id=7, slug="salon", token=TOKEN, servicio="Corte largo", extras=[EXTRA],
                        prestador_id=4, servicio_id=2, prestador="Sofía", precio=145, estado="activa",
                        hora_inicio="10:30", hora_fin="11:15", fecha=carga["fecha"], cliente_nombre="Ana",
                        cliente_telefono="2281112233")
            datos = cita
        elif ruta == f"/cita/{TOKEN}/reprogramar":
            assert carga["hora"] == "11:30"
            cita.update(fecha=carga["fecha"], hora_inicio="11:30", hora_fin="12:15")
            datos = cita
        elif ruta == f"/cita/{TOKEN}/cancelar":
            cita["estado"] = "cancelada"
            datos = cita
        elif ruta == f"/cita/{TOKEN}":
            datos = cita
        elif ruta == "/auth/google":
            assert carga == {"credential": "identidad-simulada"}
            if not estado.get("google_registrado"):
                return route.fulfill(status=404, headers=headers, json={})
            datos = {"access_token": JWT_DUENO}
        elif ruta == "/auth/google/registro":
            assert carga["credential"] == "identidad-simulada" and carga["slug"] == "salon"
            assert carga["acepta_privacidad"] and carga["confirma_condiciones"]
            datos = {"access_token": JWT_DUENO}
        elif ruta == "/login":
            if carga["email"] == "error@example.org":
                return route.fulfill(status=401, json={"detail": "Datos incorrectos."}, headers=headers)
            datos = {"rol": "admin", "access_token": "admin-de-prueba"}
        elif ruta == "/admin/negocios" and r.method == "POST":
            assert "password" not in carga
            datos = {"id": 8, "slug": carga["slug"], "invitacion": "z" * 43}
        elif ruta == "/auth/activar":
            assert carga["invitacion"] == "z" * 43 and carga["acepta_privacidad"] is True
            assert carga["confirma_condiciones"] is True and carga["condiciones_version"] == "2026-12-29-borrador"
            assert carga["aviso_version"] == "2026-12-29-borrador"
            datos = {"mensaje": "Cuenta activada"}
        elif ruta == "/admin/negocios":
            datos = {"pagina": 1, "total": 1, "paginas": 1, "clics": {}, "giros": [], "negocios": [
                {"id": 7, "nombre": "Estudio", "slug": "salon", "activo": True, "publicado": True,
                 "nivel": "barberia", "cupo": 5, "profesionales": 1, "citas": 0, "alta": "2026-12-01"}]}
        elif ruta == "/admin/negocios/7/cobros":
            datos = []
        elif ruta == "/admin/negocios/7/catalogo":
            datos = {"servicios": [RAIZ], "prestadores": [PERSONA]}
        elif ruta == "/admin/negocios/7/prestadores/4" and r.method == "PUT":
            assert not carga["activo"]
            datos = {"mensaje": "Prestador actualizado", "cantidad_conflictos": 1}
        elif ruta == "/admin/negocios/7/prestadores/4/horarios":
            if r.method == "PUT":
                estado["semana_admin"] = carga["rangos"]
                datos = {"mensaje": "Horario guardado", "cantidad_conflictos": 2}
            else:
                datos = estado.get("semana_admin", [{"dia_semana": 1, "hora_inicio": "09:00", "hora_fin": "20:00"}])
        elif ruta == "/yo/salir" and r.method == "POST":
            datos = {"mensaje": "Sesión cerrada"}
        elif ruta == "/yo":
            estado["peticiones_yo"] += 1
            if estado["sesion_expirada"]:
                return route.fulfill(status=401, json={"detail": "Sesión expirada"}, headers=headers)
            datos = {"nombre_negocio": estado["apariencia"]["nombre"], "slug": "salon",
                     "email": "dueno@example.org", "logo_url": estado["apariencia"].get("logo_url")}
        elif ruta == "/panel/agenda":
            if estado.get("fallo_agenda"):
                return route.fulfill(status=503, json={"detail": "Temporal"}, headers=headers)
            datos = [cita] if parse_qs(u.query).get("fecha") == [cita.get("fecha")] else []
        elif ruta == "/panel/prestadores":
            datos = [dict(PERSONA, tiene_horario=bool(estado["horarios"]))]
        elif ruta == "/panel/servicios":
            datos = [estado["servicio"], VARIANTE]
        elif ruta == "/panel/servicios/extras":
            datos = [EXTRA]
        elif ruta in ("/panel/servicios/1/variantes", "/panel/servicios/1/extras") and r.method == "POST":
            estado.setdefault(ruta.split("/")[-1][:-1], []).append(carga["precio"])
            datos = {"id": 9}
        elif ruta == "/panel/servicios/1" and r.method == "PUT":
            if "retiro" in estado:
                estado["retiro"].append(carga.get("confirmar_afectadas"))
                if not carga.pop("confirmar_afectadas", None):
                    return route.fulfill(status=409, headers=headers, json={"detail": {
                        "codigo": "CONFIRMAR_RETIRO", "cantidad": 1, "citas": ["Ana · 11:30"], "firma": "firma-1"}})
            estado["servicio"].update(carga)
            datos = {"mensaje": "Servicio actualizado"}
        elif ruta == "/panel/apariencia":
            if r.method == "PUT":
                escrituras.append(ruta)
                if estado["guardado_falla"]:
                    return route.fulfill(status=409, json={"detail": "No se guardó"}, headers=headers)
                estado["apariencia"].update(carga)
            datos = estado["apariencia"]
        elif ruta == "/panel/prestadores/4/horarios":
            if r.method == "PUT":
                escrituras.append(ruta)
                estado["horarios"] = carga["rangos"]
            datos = estado["horarios"]
        else:
            return route.fulfill(status=404, json={"detail": "Ruta sin respuesta de prueba"}, headers=headers)
        return route.fulfill(json=datos, headers=headers)

    ctx.route("**/*", atender)
    page.goto(SITIO + "/cita.html?n=salon")
    assert page.evaluate("hora12('00:00')") == "12:00 am"
    assert page.evaluate("hora12('12:00')") == "12:00 pm"
    assert "11:30 pm – medianoche del día siguiente" in page.evaluate("""htmlResumen({
        hora_inicio: "23:30", hora_fin: "24:00", fecha: "2032-02-10", precio: 150
    })""")
    progreso = page.locator(".reserva-progreso")
    expect(progreso.get_by_role("listitem")).to_have_count(5)
    expect(progreso.locator('[aria-current="step"]')).to_have_text("Servicio")
    if tactil:
        page.evaluate("actualizarResumenReserva('prestador')")
        compacto = page.locator("#paso-actual")
        expect(compacto).to_be_visible()
        expect(compacto).to_have_text("Paso 2 de 5 · Profesional")
        page.evaluate("actualizarResumenReserva('servicio')")
    page.get_by_role("button", name="Corte largo", exact=False).click()
    page.get_by_role("checkbox", name="Agregar Peinado").check()
    page.get_by_role("button", name="Continuar", exact=True).click()
    expect(page.locator("#tira-dias button")).to_have_count(30)
    page.locator("#tira-dias button").nth(1).click()
    expect(page.locator("#lista-horas .hora.ocupada")).to_be_disabled()
    page.locator("#lista-horas [data-hora='10:30']").click()
    expect(page.locator("#seleccion-reserva")).to_contain_text("$145")
    expect(progreso.locator('[aria-current="step"]')).to_have_text("Confirmación")
    if tactil:
        expect(compacto).to_have_text("Paso 5 de 5 · Confirmación")
        for escala in ("100%", "200%"):
            page.evaluate("s => document.documentElement.style.fontSize = s", escala)
            assert compacto.evaluate("""el => {
                const rango = document.createRange();
                rango.setStart(el.firstChild, el.textContent.indexOf("Confirmación"));
                rango.setEnd(el.firstChild, el.textContent.length);
                return rango.getClientRects().length === 1 && el.scrollWidth <= el.clientWidth;
            }""")
        page.evaluate("document.documentElement.style.fontSize = ''")
    else:
        expect(page.locator("#paso-actual")).to_be_hidden()
        assert progreso.evaluate("el => [...el.children].every(li => li.scrollWidth <= li.clientWidth)")
    assert page.evaluate("(ancho) => document.documentElement.scrollWidth <= ancho", viewport["width"])
    page.locator("#cli-nombre").fill("Ana")
    page.locator("#cli-telefono").fill("2281112233")
    page.locator("#btn-confirmar").click()
    expect(page.get_by_role("heading", name="Cita confirmada")).to_be_visible()

    page.evaluate("""Object.defineProperty(navigator, 'clipboard', { configurable: true,
        value: { writeText: async () => { throw new Error('Sin permiso'); } } })""")
    page.locator("#btn-copiar").click()
    copia = page.locator("dialog.decision")
    expect(copia.get_by_role("textbox")).to_have_value(page.locator("#listo-enlace").get_attribute("href"))
    copia.get_by_role("button", name="Copiar").click()
    expect(copia.get_by_role("status")).to_contain_text("Mantén presionado")
    copia.get_by_text("Volver").click()
    expect(page.locator("#btn-copiar")).to_be_focused()
    page.locator("#listo-enlace").click()
    page.get_by_role("button", name="Cambiar la hora").click()
    expect(page.locator("#rep-tira-dias button")).to_have_count(30)
    page.locator("#rep-tira-dias button").nth(2).click()
    page.locator("#rep-lista-horas [data-hora='11:30']").click()
    page.get_by_role("button", name="Confirmar el cambio").click()
    expect(page.locator("#cita-msg")).to_contain_text("cambiamos tu cita")

    # Este JWT de prueba solo activa la interfaz; todas las respuestas de la API son simuladas.
    page.evaluate("(token) => localStorage.setItem('citas_token', token)", JWT_DUENO)
    bibliotecas = []
    page.on("request", lambda r: bibliotecas.append(urlsplit(r.url).path) if "/vendor/" in r.url else None)
    page.goto(SITIO + "/panel.html")
    assert page.evaluate("_cuandoCita('2032-02-10', '24:00')").endswith("medianoche del día siguiente")
    assert page.evaluate("""[...document.querySelectorAll('link[integrity]')].every(l => l.sheet !== null)""")
    assert page.evaluate("typeof Coloris === 'undefined' && typeof QRCode === 'undefined'")
    calendario = page.locator("#agenda-calendario")
    plegar = page.locator("#agenda-plegar")
    expect(page.locator("#agenda-lista")).to_contain_text("No hay citas")
    if tactil:
        expect(calendario).to_be_hidden()
        plegar.press("Enter")
        expect(plegar).to_have_attribute("aria-expanded", "true")
        expect(calendario).to_be_visible()
        page.keyboard.press("Escape")
        expect(plegar).to_be_focused()
        expect(calendario).to_be_hidden()
        plegar.click()
    else:
        expect(calendario).to_be_visible()
        expect(plegar).to_be_hidden()
    page.locator(f'#agenda-dias [data-fecha="{cita["fecha"]}"]').click()
    expect(page.locator("#agenda-lista")).to_contain_text("Ana")
    expect(page.locator("#agenda-servicio-libre")).to_have_value("2")
    expect(page.locator("#agenda-horas-libres button").first).to_be_visible()
    assert page.evaluate("(ancho) => document.documentElement.scrollWidth <= ancho", viewport["width"])
    if tactil:
        expect(calendario).to_be_hidden()
        expect(plegar).to_be_focused()
    for cantidad in (1, 5):
        if cantidad == 5:
            page.evaluate("""() => {
                for (let i = 1; i < 5; i++) document.querySelector("#agenda-prestador").add(new Option("Profesional ".repeat(8), i + 4));
            }""")
            cita["cliente_nombre"] = "Ana María del Carmen Rodríguez Hernández López"
            cita["prestador"] = "José Antonio Fernández Martínez"
            page.evaluate("actualizarAgenda()")
        for ancho in ([320, 360] if viewport["width"] == 360 else [viewport["width"]]):
            page.set_viewport_size(dict(viewport, width=ancho))
            page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
            acciones = page.locator("#agenda-lista .acciones").first
            assert acciones.evaluate("""el => {
                const limite = document.querySelector("#barra-inferior").getBoundingClientRect().top || innerHeight;
                const hora = document.querySelector("#agenda-lista .tarjeta-hora");
                return el.getBoundingClientRect().bottom <= limite && document.documentElement.scrollWidth <= innerWidth
                    && hora.scrollWidth <= hora.clientWidth + 1;
            }"""), (ancho, acciones.bounding_box())
    cita.update(cliente_nombre="Ana", prestador="Sofía")
    aviso = page.locator("#agenda-desactualizada")
    estado["fallo_horas"] = True
    page.evaluate("actualizarAgenda()")
    reintentar = page.locator("#agenda-horas-reintentar")
    expect(reintentar).to_be_visible()
    expect(page.locator("#agenda-horas-libres button")).to_have_count(0)
    expect(page.locator("#agenda-horas-estado")).to_contain_text("09:00")
    expect(aviso).to_be_hidden()
    estado["fallo_horas"] = False
    reintentar.click()
    expect(page.locator("#agenda-horas-libres button")).to_have_count(2)
    expect(reintentar).to_be_hidden()
    estado["fallo_agenda"] = True
    page.evaluate("actualizarAgenda()")
    expect(aviso).to_be_hidden()
    page.evaluate("actualizarAgenda()")
    expect(aviso).to_be_visible()
    expect(aviso).to_contain_text("09:00")
    if tactil:
        assert aviso.locator("button").evaluate("""boton =>
            boton.getBoundingClientRect().bottom <= document.querySelector("#barra-inferior").getBoundingClientRect().top
        """)
    expect(page.locator("#agenda-lista")).to_contain_text("Ana")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    estado["fallo_agenda"] = False
    aviso.get_by_role("button", name="Reintentar").click()
    expect(aviso).to_be_hidden()
    estado["fallo_agenda"] = True
    page.evaluate("actualizarAgenda()")
    expect(aviso).to_be_hidden()
    page.evaluate("actualizarAgenda()")
    expect(aviso).to_be_visible()
    estado["fallo_agenda"] = False
    page.evaluate("actualizarAgenda()")
    expect(aviso).to_be_hidden()
    # Al regresar se actualiza incluso con Más abierto, sin perder el foco.
    mas = page.locator('[data-panel-action="agenda-ver-mas"]').first
    mas.click()
    cancelar = page.locator('[data-panel-action="agenda-cancelar"]').first
    decision = page.locator("dialog.decision[open]")
    cancelar.click()
    expect(decision).to_contain_text("Ana")
    expect(decision).to_contain_text(cita["hora_inicio"])
    expect(decision.get_by_text("Volver")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(decision.get_by_text("Cancelar cita")).to_be_focused()
    page.keyboard.press("Tab")
    expect(decision.get_by_text("Volver")).to_be_focused()
    assert page.evaluate('pedirDecision({titulo:"Otra", accion:"Otra"})') is None
    page.keyboard.press("Escape")
    expect(cancelar).to_be_focused()
    cancelar.click()
    page.mouse.click(3, 3)
    expect(decision).to_have_count(0)
    expect(cancelar).to_be_focused()
    cancelar.click()
    page.evaluate("() => { _citasAgenda[0].version = 42; }")
    decision.get_by_text("Cancelar cita").click()
    expect(cancelar).to_be_enabled()
    cancelar.focus()
    cita["cliente_nombre"] = "Ana María"
    page.clock.set_fixed_time(datetime(2032, 2, 11, 6, 1, tzinfo=timezone.utc))
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator("#agenda-lista")).to_contain_text("Ana María")
    expect(mas).to_have_attribute("aria-expanded", "true")
    expect(cancelar).to_be_focused()
    expect(page.locator("#agenda-lectura")).to_contain_text("00:01")
    expect(page.locator("#agenda-fecha")).to_have_value(cita["fecha"])
    cita["cliente_nombre"] = "Ana"
    page.locator('[data-panel-click="hoy-agenda"]').click()
    expect(page.locator("#agenda-fecha")).to_have_value("2032-02-11")
    page.clock.set_fixed_time(datetime(2032, 2, 12, 6, 1, tzinfo=timezone.utc))
    page.evaluate("actualizarAgenda()")
    expect(page.locator("#agenda-fecha")).to_have_value("2032-02-12")
    page.clock.set_fixed_time(datetime(2032, 2, 10, 15, tzinfo=timezone.utc))
    page.evaluate("actualizarAgenda()")
    origen = page.locator('[data-panel-click="nueva-cita-nav"]' if tactil else ".agenda-crear")
    origen.click()
    ventana = page.get_by_role("dialog", name="Nueva cita")
    expect(ventana).to_be_visible()
    expect(ventana.get_by_role("heading", level=2, name="Nueva cita")).to_be_visible()
    cerrar = ventana.get_by_role("button", name="Cerrar", exact=True)
    cerrar.focus()
    page.keyboard.press("Tab")
    assert ventana.evaluate("el => el.contains(document.activeElement)")
    page.keyboard.press("Shift+Tab")
    expect(cerrar).to_be_focused()
    assert page.locator("#contenido").evaluate("el => el.inert")
    for escala in ("200%", ""):
        page.evaluate("s => document.documentElement.style.fontSize = s", escala)
        assert ventana.evaluate("el => el.scrollWidth <= el.clientWidth")
        assert ventana.locator(".dia-ficha").first.evaluate("el => el.scrollHeight <= el.clientHeight && el.scrollWidth <= el.clientWidth")
    page.keyboard.press("Escape")
    expect(ventana).to_be_hidden()
    expect(origen).to_be_focused()
    assert not page.locator("#contenido").evaluate("el => el.inert")
    # La navegación usa los mismos cargadores que el menú. Los guardados se disparan con los botones.
    page.evaluate('irA("enlace")')
    expect(page.locator("#enlace-url")).to_have_value(SITIO + "/cita.html?n=salon")
    expect(page.locator("#descargar-qr")).to_be_enabled()
    assert page.evaluate("typeof Coloris === 'undefined' && typeof QRCode === 'function'")
    expect(page.locator("#enlace-qr img")).to_have_attribute("alt", "")
    expect(page.locator("#enlace-qr")).to_have_attribute("aria-hidden", "true")
    expect(page.get_by_role("textbox", name="Enlace de tu página de citas")).to_have_value(SITIO + "/cita.html?n=salon")
    page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
        configurable: true, value: { writeText: async texto => { window.textoCopiado = texto; } }
    })""")
    page.get_by_role("button", name="Copiar enlace", exact=True).click()
    assert page.evaluate("window.textoCopiado") == SITIO + "/cita.html?n=salon"
    assert estado["peticiones_yo"] == 1
    assert page.evaluate("JSON.parse(localStorage.getItem('citas_ficha:1'))") == {
        "nombre_negocio": "Estudio Norte", "slug": "salon", "logo_url": None, "id_negocio": 7,
    }

    page.evaluate('irA("servicios")')
    page.locator('[data-panel-action="servicio-editar"][data-id="1"]').click()
    expect(page.locator("#srv-precio")).to_have_value("100")
    estado["servicio"].update(precio=180, duracion_min=45)
    page.locator("#srv-nombre").fill("Corte nuevo")
    estado["retiro"] = []
    guardar_servicio = page.locator("#btn-guardar-servicio")
    guardar_servicio.click()
    expect(decision).to_contain_text("Ana · 11:30")
    page.keyboard.press("Escape")
    expect(page.locator("#modal-servicio")).to_be_visible()
    expect(guardar_servicio).to_be_focused()
    guardar_servicio.click()
    expect(decision).to_be_visible()
    page.evaluate("document.querySelector('#srv-nombre').value = 'Otro'")
    decision.get_by_text("Guardar cambio").click()
    expect(guardar_servicio).to_be_enabled()
    assert estado["retiro"] == [None, None]
    page.locator("#srv-nombre").fill("Corte nuevo")
    guardar_servicio.click()
    decision.get_by_text("Guardar cambio").click()
    expect(page.locator("#toast")).to_have_text("Servicio actualizado")
    assert estado.pop("retiro") == [None, None, None, "firma-1"]
    assert estado["servicio"] == dict(RAIZ, nombre="Corte nuevo", precio=180, duracion_min=45)


    for tipo, prefijo, accion in (("variante", "var", "nueva-variante"), ("extra", "ext", "nuevo-extra")):
        page.locator(f'[data-panel-action="servicio-{accion}"]').click()
        page.locator(f"#{prefijo}-nombre").fill("Cortesía")
        precio = page.locator(f"#{prefijo}-precio")
        guardar_precio = page.locator(f"#btn-guardar-{tipo}")
        guardar_precio.click()
        expect(precio).to_be_focused()
        expect(precio).to_have_attribute("aria-invalid", "true")
        expect(precio).to_have_attribute("aria-describedby", f"{prefijo}-precio-error")
        expect(page.locator(f"#{prefijo}-precio-error")).to_contain_text("precio")
        assert tipo not in estado
        assert page.locator(f"#modal-{tipo} .modal-caja").evaluate("el => el.scrollWidth <= el.clientWidth")
        precio.fill("0")
        expect(precio).not_to_have_attribute("aria-invalid", "true")
        guardar_precio.click()
        expect(page.locator(f"#modal-{tipo}")).to_be_hidden()
        assert estado[tipo] == [0]

    probar_catalogo_fluido(page)

    for tema in ("light", "dark"):
        expect(page.locator("body")).to_have_attribute("data-theme", tema)
        for selector in ("#pantalla-recordatorios > .text-muted", "#pantalla-apariencia .ap-vista > .text-muted"):
            verificar_contraste(page.locator(selector))
        page.evaluate("alternarTemaPanel()")
    page.evaluate('irA("apariencia")')
    guardar = page.locator("#btn-guardar-apariencia")
    expect(guardar).to_be_enabled()
    # El logo actualizado en otro dispositivo debe llegar también a la barra y a la ficha.
    logo = "/publico/salon/imagen/logo?v=nuevo"
    estado["apariencia"]["logo_url"] = logo
    page.wait_for_function("typeof Coloris === 'function'")
    page.evaluate('irA("enlace"); irA("apariencia")')
    for nombre in ("coloris", "qrcode"):
        assert sum(ruta.endswith(f"/{nombre}.min.js") for ruta in bibliotecas) == 1, bibliotecas
    expect(page.locator("#ap-logo-vista")).to_have_attribute("src", f"http://{API}{logo}")
    expect(page.locator("#barra-logo")).to_have_attribute("src", f"http://{API}{logo}")
    assert page.evaluate("JSON.parse(localStorage.getItem('citas_ficha:1')).logo_url") == logo

    # Una nueva credencial de la misma cuenta se valida en /yo y mantiene el borrador.
    otra_pestana = ctx.new_page()
    otra_pestana.goto(SITIO + "/privacidad.html")
    page.locator("#ap-nombre").fill("Nombre nuevo")
    page.evaluate("window.documentoAntesDeRenovar = true")
    with page.expect_response(lambda r: urlsplit(r.url).path == "/yo" and r.request.method == "GET"
                              and r.request.headers.get("authorization") == f"Bearer {JWT_RENOVADO}"):
        otra_pestana.evaluate("(token) => localStorage.setItem('citas_token', token)", JWT_RENOVADO)
    page.wait_for_function("(token) => sesionCachePanel?.token === token && !sesionCachePanel.renovacionPendiente",
                           arg=JWT_RENOVADO)
    assert page.evaluate("window.documentoAntesDeRenovar && hayCambiosApariencia()")
    expect(page.locator("#ap-nombre")).to_have_value("Nombre nuevo")
    otra_pestana.close()
    estado["guardado_falla"] = True
    guardar.click()
    expect(page.locator("#toast")).to_have_text("No se guardó")
    expect(page.locator("#ap-nombre")).to_have_value("Nombre nuevo")
    assert page.evaluate("JSON.parse(localStorage.getItem('citas_ficha:1')).nombre_negocio") == "Estudio Norte"
    estado["guardado_falla"] = False
    guardar.click()
    expect(page.locator("#toast")).to_have_text("Apariencia guardada")
    assert page.evaluate("JSON.parse(localStorage.getItem('citas_ficha:1')).nombre_negocio") == "Nombre nuevo"

    estado["apariencia"]["mensaje_bienvenida"] = "Editado desde otro dispositivo"
    page.locator("#ap-nombre").fill("Borrador")
    guardar.click()
    expect(page.locator("#toast")).to_contain_text("La apariencia cambió en otro dispositivo")
    expect(page.locator("#ap-nombre")).to_have_value("Borrador")
    assert escrituras == ["/panel/apariencia"] * 2

    page.locator("#nav-nueva").evaluate("b => b.click()")
    decision = page.locator("dialog.decision[open]")
    expect(decision).to_contain_text("Cambios sin guardar")
    page.keyboard.press("Escape")
    expect(page.locator("#modal-cita")).to_be_hidden()
    expect(page.locator("#ap-nombre")).to_have_value("Borrador")
    page.evaluate('() => { irA("horarios"); }')
    decision.get_by_text("Salir sin guardar").click()
    guardar_horario = page.locator("#btn-guardar-horarios")
    expect(guardar_horario).to_be_enabled()
    expect(page.locator("#horarios-semana").get_by_role("heading", level=2)).to_have_count(3)
    hora = page.locator('#horarios-semana [type="time"]').first
    hora.fill("10:00")
    estado["horarios"][0]["hora_fin"] = "18:00"
    guardar_horario.click()
    expect(page.locator("#toast")).to_contain_text("El horario cambió en otro dispositivo")
    expect(hora).to_have_value("10:00")
    assert escrituras == ["/panel/apariencia"] * 2

    estado["sesion_expirada"] = True
    page.evaluate("iniciarPanel()")
    expect(page.locator("#pantalla-login")).to_be_visible()
    expect(page.locator("#pantalla-arranque")).to_be_hidden()
    expect(page.get_by_role("button", name="Google simulado")).to_be_visible()
    assert page.evaluate("localStorage.getItem('citas_ficha:1')") is None
    assert page.evaluate("localStorage.getItem('citas_token')") is None
    estado["sesion_expirada"] = False
    page.evaluate("(token) => localStorage.setItem('citas_token', token)", JWT_DUENO)
    page.evaluate("iniciarPanel()")
    with page.expect_request(lambda r: r.method == "POST" and urlsplit(r.url).path == "/yo/salir") as salida:
        page.evaluate("cerrarSesion()")
    assert salida.value.headers["authorization"] == "Bearer " + JWT_DUENO
    assert page.evaluate("localStorage.getItem('citas_token')") is None
    page.reload()
    expect(page.locator("#pantalla-arranque")).to_be_hidden()
    expect(page.locator("#pantalla-login")).to_be_visible()
    verificar_error_acceso(page)
    google = page.get_by_role("button", name="Google simulado")
    estado["google_registrado"] = True
    google.click()
    expect(page.locator("#pantalla-horarios")).to_be_visible()
    expect(page.locator("#pantalla-arranque")).to_be_hidden()
    page.evaluate("cerrarSesion(); localStorage.removeItem('citas_pantalla')")
    estado["google_registrado"] = False
    google.click()
    giro = page.get_by_role("combobox", name="Giro del negocio")
    expect(giro).to_be_visible()
    expect(page.locator('label[for="registro-tipo"]')).to_be_visible()
    for nombre in ("nombre", "whatsapp", "repetir_whatsapp", "slug"):
        campo = page.locator(f'input[name="{nombre}"]')
        etiqueta = page.locator(f'label[for="registro-{nombre}"]')
        expect(etiqueta).to_be_visible()
        expect(campo).to_have_accessible_name(etiqueta.inner_text())
        expect(campo).to_have_attribute("aria-describedby", "registro-msg")
    expect(page.locator("#registro-msg")).to_have_role("alert")
    page.locator('input[name="slug"]').fill("A" * 60)
    registro = page.locator("[data-slug]").locator("..")
    expect(registro).to_have_text("citas.sancodex.com/" + "a" * 60)
    for escala in ("200%", ""):
        page.evaluate("s => document.documentElement.style.fontSize = s", escala)
        assert registro.evaluate("el => el.scrollWidth <= el.clientWidth")
        assert giro.evaluate("el => el.form.scrollWidth <= el.form.clientWidth && el.form.parentElement.scrollWidth <= innerWidth")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#registro-nombre").fill("Estudio Norte")
    page.locator("#registro-tipo").select_option("barberia")
    page.locator("#registro-zona").select_option("America/Mexico_City")
    page.locator("#registro-whatsapp").fill("2281112233")
    page.locator("#registro-repetir_whatsapp").fill("2281112233")
    page.locator("#registro-slug").fill("salon")
    for nombre in ("acepta_privacidad", "confirma_condiciones"):
        page.locator(f'input[name="{nombre}"]').check()
    page.get_by_role("button", name="Crear mi negocio", exact=True).click()
    expect(page.locator("#pantalla-agenda")).to_be_visible()
    expect(page.locator("#pantalla-arranque")).to_be_hidden()
    expect(page.locator("#pantalla-login")).to_be_hidden()
    page.goto(SITIO + f"/cita.html?n=salon#t={TOKEN}")
    page.get_by_role("button", name="Cancelar mi cita").click()
    expect(decision).to_contain_text("11:30")
    if tactil:
        assert decision.evaluate("el => Math.abs(el.getBoundingClientRect().bottom - innerHeight) < 2")
    decision.get_by_text("Cancelar cita").click()
    expect(page.locator("#cita-estado")).to_have_text("Cita cancelada")
    page.evaluate("localStorage.setItem('citas_admin_token', 'admin-de-prueba')")
    page.goto(SITIO + "/admin.html")
    expect(page.locator("#pantalla-login")).to_be_visible()
    assert page.evaluate("localStorage.getItem('citas_admin_token')") is None
    verificar_error_acceso(page)
    expect(page.locator("#login-codigo")).to_have_attribute("aria-describedby", "login-msg")
    expect(page.locator("#toast")).to_have_role("status")
    page.evaluate("mostrarToast('Aviso de prueba')")
    expect(page.locator("#toast")).to_have_text("Aviso de prueba")
    page.locator("#login-email").fill("admin@example.org")
    page.locator("#login-pass").fill("prueba-local")
    page.locator("#btn-login").click()
    assert page.evaluate("_hora12('24:00')") == "medianoche del día siguiente"
    assert page.evaluate("_hora12('12:00')") == "12:00 p.m."

    salir = page.get_by_role("button", name="Salir", exact=True)
    expect(salir).to_be_visible()
    contraste = salir.evaluate(r"""el => {
        const luminancia = color => {
            const rgb = color.match(/\d+/g).slice(0, 3).map(n => Number(n)/255)
                .map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4);
            return .2126*rgb[0] + .7152*rgb[1] + .0722*rgb[2];
        };
        const estilo = getComputedStyle(el);
        const fondo = estilo.backgroundColor === "rgba(0, 0, 0, 0)"
            ? getComputedStyle(el.parentElement).backgroundColor : estilo.backgroundColor;
        const a = luminancia(estilo.color), b = luminancia(fondo);
        return (Math.max(a, b)+.05)/(Math.min(a, b)+.05);
    }""")
    assert contraste >= 4.5, contraste
    page.keyboard.press("Tab")
    expect(salir).to_be_focused()
    assert salir.evaluate("el => getComputedStyle(el).outlineStyle !== 'none'")

    def verificar_dialogo(nombre, origen):
        modal = page.locator("#modal-" + nombre)
        expect(modal).to_be_visible()
        assert modal.evaluate("el => el.contains(document.activeElement)")
        if nombre == "vence":
            expect(page.get_by_label("Fecha de vencimiento")).to_be_visible()
            expect(page.locator('label[for="vence-fecha"]')).to_be_visible()
        expect(modal).to_have_role("dialog")
        expect(modal).to_have_accessible_name(modal.locator("h5").inner_text())
        assert page.locator("#contenido").evaluate("el => el.inert")
        if nombre == "horario":
            assert page.locator("#modal-catalogo").evaluate("el => el.inert")
        modal.locator("button").last.focus()
        for tecla in ("Tab", "Shift+Tab", "Tab"):
            page.keyboard.press(tecla)
            assert modal.evaluate("el => el.contains(document.activeElement)")
        page.keyboard.press("Escape")
        expect(modal).to_be_hidden()
        expect(origen).to_be_focused()

    for nombre, accion in (("vence", "vence"), ("factor", "factor"), ("catalogo", "catalogo"), ("alta", "alta")):
        origen = page.locator(f'[data-admin-action="abrir-{accion}"], [data-admin-click="abrir-{accion}"]')
        origen.focus()
        origen.press("Enter")
        verificar_dialogo(nombre, origen)

    page.locator('[data-admin-action="abrir-catalogo"]').click()
    page.locator('[data-admin-click="catalogo-equipo"]').click()
    abrir = page.locator('[data-admin-action="abrir-horario"]')
    abrir.focus()
    abrir.press("Enter")
    verificar_dialogo("horario", abrir)
    abrir.click()
    inicio = page.locator('#horarios-semana [type="time"]').first
    expect(inicio).to_have_value("09:00")
    inicio.fill("10:00")
    inicio.blur()
    expect(page.locator("#hor-resumen")).to_contain_text("10:00 a.m.")
    lunes = page.locator('[data-panel-action="horario-alternar-dia"][data-dia="0"]')
    lunes.click()
    expect(lunes).to_have_attribute("aria-pressed", "true")
    distinto = page.locator('[data-panel-action="horario-alternar-distinto"][data-dia="1"]')
    distinto.click()
    page.locator('.hor-distinto [type="time"]').first.fill("11:00")
    agregar = page.locator('[data-panel-action="horario-agregar-descanso"][data-clave="g"]')
    agregar.click()
    page.get_by_role("button", name="Quitar descanso").click()
    expect(page.locator(".hor-descanso")).to_have_count(0)
    agregar.click()
    page.locator('.hor-descanso [type="time"]').last.fill("16:30")
    expect(page.locator("#hor-resumen")).to_contain_text("4:30 p.m.")
    assert page.locator("#modal-horario .modal-caja").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator("#btn-horario").click()
    expect(page.locator("#modal-horario")).to_be_hidden()
    aviso = page.locator("#cat-conflictos")
    expect(aviso).to_be_in_viewport()
    expect(aviso).to_contain_text("2 citas")
    assert estado["semana_admin"] == [
        {"dia_semana": 0, "hora_inicio": "10:00", "hora_fin": "15:00"},
        {"dia_semana": 0, "hora_inicio": "16:30", "hora_fin": "20:00"},
        {"dia_semana": 1, "hora_inicio": "11:00", "hora_fin": "20:00"},
    ]
    abrir.click()
    expect(inicio).to_have_value("10:00")
    expect(lunes).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#hor-resumen")).to_contain_text("4:30 p.m.")
    expect(page.locator("#hor-resumen")).to_contain_text("11:00 a.m.")
    page.locator('[data-admin-click="cerrar-horario"]').click()
    page.locator('[data-admin-action="editar-prestador"]').click()
    page.locator("#pre-activo").uncheck()
    page.locator("#btn-prestador").click()
    expect(aviso).to_contain_text("1 cita ")
    expect(aviso).to_be_in_viewport()
    assert page.locator("#modal-catalogo .modal-caja").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator('[data-admin-click="cerrar-catalogo"]').click()
    page.locator('[data-admin-click="abrir-alta"]').click()
    page.locator("#alta-nombre").fill("Estudio Prueba")
    vista = page.locator("#alta-slug-vista")
    expect(vista).to_have_text("citas.sancodex.com/estudio-prueba")
    page.locator("#alta-slug").fill("B" * 60)
    expect(vista).to_have_text("citas.sancodex.com/" + "b" * 60)
    assert vista.evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator("#alta-slug").fill("estudio-prueba")
    page.locator("#alta-zona").select_option("America/Mexico_City")
    page.locator("#alta-email").fill("estudio@example.org")
    page.locator("#btn-alta").click()
    expect(page.locator("#modal-listo")).to_be_visible()
    texto = page.locator("#listo-texto").input_value()
    enlace = SITIO + "/cuenta/activar.html#invitacion=" + "z" * 43
    assert enlace in texto and "contraseña" not in texto.lower()
    assert SITIO + "/panel.html" in texto and SITIO + "/cita.html?n=estudio-prueba" in texto
    verificar_dialogo("listo", page.locator('[data-admin-click="abrir-alta"]'))
    expect(page.locator("#listo-texto")).to_have_value("")
    activar = ctx.new_page()
    activar.goto(enlace)
    assert "#" not in activar.url and activar.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for campo in ("nueva", "repetir"):
        activar.locator("#" + campo).fill("solo-para-pruebas")
    activar.locator("#acepto").check()
    assert not activar.locator("#activar").evaluate("f => f.checkValidity()")
    activar.locator("#condiciones-leidas").check()
    activar.locator("#activar button").click()
    expect(activar.locator("#entrar")).to_be_visible()
    activar.close()
    with page.expect_request(lambda r: r.method == "POST" and urlsplit(r.url).path == "/yo/salir") as salida:
        page.locator('[data-admin-click="cerrar-sesion"]').click()
    assert salida.value.headers["authorization"] == "Bearer admin-de-prueba"
    assert page.evaluate("localStorage.getItem('citas_admin_token')") is None
    assert not errores, errores
    assert not infracciones, infracciones
    # Control positivo: Chromium debe informar de un script inline sin impedirlo.
    with page.expect_request(SITIO + "/__csp"):
        page.add_script_tag(content="window.controlCsp = true")
    assert page.evaluate("window.controlCsp") is True
    ctx.close()


def probar_movimiento(browser, ancho):
    page = browser.new_page(viewport={"width": ancho, "height": 800}, reduced_motion="no-preference")
    # Instalar los estilos antes de insertar los controles, como en las páginas reales.
    for hoja in ("panel", "dialogos"):
        page.add_style_tag(path=WEB / "css" / f"{hoja}.css")
    page.evaluate("html => { document.body.innerHTML = html; }", """<button id="origen">Cambiar</button><div id="toast"></div>
        <div class="modal-fondo"><div class="modal-caja">Formulario</div></div>
        <div class="acciones acciones-mas oculto">Otras acciones</div>
        <div id="menu-lateral"><div id="menu-fondo"></div><nav id="menu-panel">
            <details class="menu-seccion"><summary>Cuenta<i class="menu-chevron">↓</i></summary>
                <button>Mi cuenta</button></details>
        </nav></div>""")
    page.add_script_tag(path=WEB / "js" / "dialogos.js")
    for movimiento in ("no-preference", "reduce"):
        page.emulate_media(reduced_motion=movimiento)
        page.evaluate("document.body.dataset.theme = 'dark'")
        resultados = page.evaluate("""async () => {
            const cambios = [];
            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            await Promise.allSettled(document.getAnimations().map(a => a.finished));
            async function medir(el, cambiar) {
                void el.offsetHeight;
                cambiar();
                const animaciones = el.getAnimations({subtree: true});
                const visibles = animaciones.filter(a => ['opacity', 'transform'].includes(a.transitionProperty));
                cambios.push(visibles.map(a => a.effect.getTiming().duration));
                await Promise.allSettled(animaciones.map(a => a.finished));
            }
            for (const [selector, clase] of [['.modal-fondo','abierto'], ['.acciones-mas','oculto'], ['#toast','visible']]) {
                const el = document.querySelector(selector);
                for (let i = 0; i < 2; ++i) await medir(el, () => el.classList.toggle(clase));
            }
            const menu = document.querySelector('#menu-lateral');
            const seccion = menu.querySelector('details');
            const movil = innerWidth < 992;
            if (movil) await medir(menu, () => menu.classList.add('abierto'));
            const estilo = getComputedStyle(seccion, '::details-content');
            const animar = matchMedia('(prefers-reduced-motion: no-preference)').matches;
            for (let i = 0; i < 2; ++i) {
                await medir(seccion, () => {
                    seccion.querySelector('summary').click();
                    if (animar && Number(estilo.opacity) !== i) throw Error("Cambio brusco de sección");
                });
                if (animar && Number(estilo.opacity) !== 1-i) throw Error("No terminó la transición");
            }
            if (movil) {
                await medir(menu, () => {
                    menu.classList.remove('abierto');
                    if (matchMedia('(prefers-reduced-motion: no-preference)').matches &&
                        getComputedStyle(menu).visibility !== 'visible') throw Error("Salida cortada");
                });
                if (getComputedStyle(menu).visibility !== 'hidden') throw Error("Menú abierto");
            }
            document.querySelector('#origen').focus();
            const respuesta = pedirDecision({titulo:'Revisar', mensaje:'Ana · 10:00', accion:'Guardar'});
            const dialogo = document.querySelector('dialog');
            await medir(dialogo, () => {});
            await medir(dialogo, () => dialogo.querySelector('.decision-accion').click());
            return [cambios, await respuesta, document.activeElement.id];
        }""")
        tiempos, confirmado, foco = resultados
        assert confirmado and foco == "origen"
        if movimiento == "reduce":
            assert not any(tiempos), tiempos
        else:
            assert all(tiempos) and all(150 <= t <= 250 for grupo in tiempos for t in grupo), tiempos
    page.close()


def probar_portada(browser):
    """B12: comprobar margen real de texto y acciones incluso con texto ampliado."""
    page = browser.new_page(service_workers="block")
    def atender(route):
        url = urlsplit(route.request.url)
        archivo = (WEB / url.path.lstrip("/")).resolve()
        if url.netloc == urlsplit(SITIO).netloc and archivo.is_relative_to(WEB) and archivo.is_file():
            return route.fulfill(path=archivo)
        return route.abort()

    page.route("**/*", atender)
    page.goto(SITIO + "/index.html")
    verificar_contraste(page.locator(".tel-horas .no").first)
    for ancho in (320, 360, 390, 1440):
        page.set_viewport_size({"width": ancho, "height": 800})
        for escala in (100, 150, 200):
            page.evaluate("n => document.documentElement.style.fontSize = n + '%'", escala)
            assert page.evaluate("""() => {
                const margen = document.querySelector(".barra").getBoundingClientRect().left;
                const elementos = document.querySelectorAll(".portada h1, .portada p, .portada .boton");
                return margen >= 16 && document.documentElement.scrollWidth <= innerWidth &&
                    elementos.length === 4 && [...elementos].every(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.left >= margen && r.right <= innerWidth - margen + 1
                            && el.scrollWidth <= el.clientWidth + 1;
                    });
            }"""), (ancho, escala)
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-css", type=Path, required=True, help="Copia local de Bootstrap 5.3.0")
    args = parser.parse_args()
    if not args.bootstrap_css.is_file():
        parser.error("--bootstrap-css debe apuntar a un archivo existente.")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM_BIN"))
        try:
            for ancho in (360, 1440):
                probar_movimiento(browser, ancho)
            probar_portada(browser)
            print("Portada verificada de 320 a 1440 px con texto hasta el 200 %")
            for ancho, alto, tactil in ((1440, 1000, False), (390, 844, True), (360, 800, True)):
                probar_recorrido(browser, {"width": ancho, "height": alto}, tactil, args.bootstrap_css)
                print(f"Recorrido público y panel verificados a {ancho} × {alto}")
        finally:
            browser.close()
