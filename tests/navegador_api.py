"""Recorridos de Chromium con el TestClient de FastAPI y MySQL desechable."""
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

from navegador import API, BOOTSTRAP_URL, ICONOS_URL, SITIO, WEB, servir_css


@pytest.fixture(params=[360, 1440])
def pagina(request, client):
    ancho = request.param
    errores = []

    def atender(route):
        peticion = route.request
        url = urlsplit(peticion.url)
        if url.netloc == urlsplit(SITIO).netloc:
            archivo = (WEB / url.path.lstrip("/")).resolve()
            if archivo.is_file() and archivo.is_relative_to(WEB):
                return route.fulfill(path=archivo)
        if peticion.url in (BOOTSTRAP_URL, ICONOS_URL):
            return servir_css(route, Path(os.getenv("TEST_BOOTSTRAP_CSS", "/tmp/agenda-bootstrap.min.css")))
        if url.netloc != API:
            return route.abort()
        cabeceras = {k: v for k, v in peticion.headers.items() if k in (
            "authorization", "content-type", "origin", "access-control-request-method",
            "access-control-request-headers")}
        respuesta = client.request(peticion.method, url.path, params=url.query, headers=cabeceras,
                                   content=peticion.post_data_buffer)
        return route.fulfill(status=respuesta.status_code, body=respuesta.content,
                             headers={k: v for k, v in respuesta.headers.items()
                                      if k.startswith("access-control-") or k in ("content-type", "x-volumen-reservas", "retry-after", "x-codigo-reserva")})

    with sync_playwright() as p:
        navegador = p.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM_BIN"))
        contexto = navegador.new_context(viewport={"width": ancho, "height": 800}, is_mobile=ancho == 360,
                                         has_touch=ancho == 360, service_workers="block", reduced_motion="reduce",
                                         timezone_id="America/Mexico_City", locale="es-MX")
        contexto.route("**/*", atender)
        page = contexto.new_page()
        page.on("pageerror", lambda error: errores.append(str(error)))
        page.set_default_timeout(8000)
        try:
            yield page
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errores, errores
        finally:
            navegador.close()


def _sesion(page, clave, usuario):
    page.goto(SITIO + "/privacidad.html")
    page.evaluate("([k,t]) => localStorage.setItem(k,t)", [clave, usuario["headers"]["Authorization"].split()[1]])


@pytest.mark.parametrize("panel", [False, True])
def test_reconfirmar_precio(pagina, panel, client, negocio, dueno, fecha_futura, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-local-de-cotizacion-solo-para-estos-ensayos")
    servicio = negocio["corte"]
    campo = pagina.locator
    if panel:
        _sesion(pagina, "citas_token", dueno)
        pagina.goto(SITIO + "/panel.html")
        expect(campo("#pantalla-agenda")).to_be_visible()
        pagina.evaluate("abrirNuevaCita()")
        campo(f'#cit-dias [data-fecha="{fecha_futura}"]').click()
        campo("#cit-nombre").fill("Ana")
        hora = campo('#cit-horas [data-hora="11:00"]')
        confirmar = campo("#btn-guardar-cita")
        mensaje, resumen = campo("#cit-msg"), campo("#cit-total")
    else:
        pagina.goto(SITIO + "/cita.html?n=" + negocio["slug"])
        campo(f'[data-accion="elegir-servicio"][data-id="{servicio}"]').click()
        campo("#lista-prestadores button").first.click()
        dia = campo(f'#tira-dias [data-fecha="{fecha_futura}"]')
        dia.click()
        hora = campo('#lista-horas [data-hora="11:00"]')
        confirmar = campo("#btn-confirmar")
        mensaje, resumen = campo("#estado-cotizacion"), campo("#resumen")
    hora.click()
    expect(resumen).to_contain_text("$150")
    if not panel:
        campo("#cli-nombre").fill("Ana")
        campo("#cli-telefono").fill("2281112233")
    cambio = client.put(f"/panel/servicios/{servicio}", headers=dueno["headers"],
                        json={"nombre": "Corte", "precio": 240, "duracion_min": 45})
    assert cambio.status_code == 200
    confirmar.click()
    expect(mensaje).to_contain_text("$240")
    expect(mensaje).to_contain_text("45 min")
    consulta = "SELECT precio FROM citas WHERE negocio_id=%s"
    assert not sql(consulta, (negocio["id"],))
    if not panel:
        dia.click()
    hora.click()
    expect(resumen).to_contain_text("$240")
    expect(resumen).to_contain_text("45 min")
    confirmar.click()
    if panel:
        expect(campo("#modal-cita")).to_be_hidden()
    else:
        expect(campo("#listo-resumen")).to_contain_text("$240")
    assert sql(consulta, (negocio["id"],)) == [{"precio": 240}]


def test_horario_superadmin(pagina, client, negocio, crear_usuario, dueno):
    admin = crear_usuario(None, "admin")
    pagina.goto(SITIO + "/admin.html")
    pagina.evaluate("t => { tokenAdmin = t; return cargarNegocios(); }", admin["headers"]["Authorization"].split()[1])
    pagina.locator(f'[data-admin-action="abrir-catalogo"][data-id="{negocio["id"]}"]').click()
    pagina.locator('[data-admin-click="catalogo-equipo"]').click()
    abrir = pagina.locator(f'[data-admin-action="abrir-horario"][data-id="{negocio["luis"]}"]')
    abrir.click()
    inicio = pagina.locator('#horarios-semana [type="time"]').first
    expect(inicio).to_have_value("09:00")
    inicio.fill("10:00")
    inicio.blur()
    pagina.locator('[data-panel-action="horario-alternar-dia"][data-dia="0"]').click()
    pagina.locator('[data-panel-action="horario-agregar-descanso"]').click()
    pagina.locator("#btn-horario").click()
    expect(pagina.locator("#modal-horario")).to_be_hidden()
    filas = client.get(f"/panel/prestadores/{negocio['luis']}/horarios", headers=dueno["headers"]).json()
    assert len(filas) == 12 and {f["dia_semana"] for f in filas} == set(range(1, 7))
    assert filas[0]["hora_inicio"] == "10:00" and filas[0]["hora_fin"] < filas[1]["hora_inicio"]
    abrir.click()
    expect(inicio).to_have_value("10:00")
    expect(pagina.locator(".hor-descanso")).to_have_count(1)


def test_inicio_con_seis_profesionales_sin_consultas_individuales(pagina, negocio, dueno, sql):
    for i in range(4):
        sql("INSERT INTO prestadores (negocio_id, nombre) VALUES (%s, %s)", (negocio["id"], f"Persona {i}"))
    _sesion(pagina, "citas_token", dueno)
    lecturas = []
    pagina.on("request", lambda r: lecturas.append(urlsplit(r.url).path) if r.method == "GET" else None)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#agenda-prestador option")).to_have_count(7)
    # Aunque el equipo anterior supere cinco, no se solicita publicar de nuevo.
    expect(pagina.locator("#onboarding-panel")).to_be_hidden()
    assert lecturas.count("/panel/prestadores") == 1
    assert [ruta for ruta in lecturas if ruta.endswith("/horarios")] == []


def test_a02_agenda_y_mis_citas_tras_vencer(pagina, client, negocio, dueno, fecha_futura, sql):
    slug = negocio["slug"]
    tokens = []
    for hora in ("10:00", "11:00"):
        reserva = client.post(f"/publico/{slug}/agendar", json={
            "prestador_id": negocio["luis"], "servicio_id": negocio["corte"], "fecha": fecha_futura,
            "hora": hora, "cliente_nombre": "Ana", "cliente_telefono": "2281112233"})
        tokens.append(reserva.json()["token"])
    sql("UPDATE negocios SET vence_el='2020-01-01' WHERE id=%s", (negocio["id"],))
    _sesion(pagina, "citas_token", dueno)
    pagina.evaluate("localStorage.setItem('citas_pantalla', 'servicios')")
    pagina.goto(SITIO + "/panel.html")
    campo = pagina.locator
    expect(campo("#aviso-plan-vencido")).to_be_visible()
    expect(campo("#pantalla-arranque:visible, #pantalla-login:visible")).to_have_count(0)
    expect(campo("#nav-nueva")).to_be_hidden()
    campo("#agenda-fecha").fill(fecha_futura)
    cancelar = campo('[data-panel-action="agenda-cancelar"]')
    expect(cancelar).to_have_count(2)
    with pagina.expect_download() as descarga:
        campo('[data-panel-click="descargar-agenda"]').click()
    texto = descarga.value.path().read_text()
    assert "Ana" in texto and all(t not in texto for t in tokens)
    cancelar.first.click()
    pagina.locator("dialog.decision").get_by_text("Cancelar cita", exact=True).click()
    expect(cancelar).to_have_count(1)
    assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pagina.evaluate("([slug,t]) => localStorage.setItem('mis_citas_'+slug,JSON.stringify(t))", [slug, tokens])
    pagina.goto(SITIO + "/cita.html?n=" + slug)
    expect(campo("#mis-citas-lista a")).to_have_count(1)
    campo("#mis-citas-lista a").click()
    expect(campo("#cita-resumen")).to_contain_text("Ana")
    expect(campo('[data-accion="abrir-reprogramar"]')).to_be_hidden()
    campo('[data-accion="cancelar-cita"]').click()
    pagina.locator("dialog.decision").get_by_text("Cancelar cita", exact=True).click()
    expect(campo("#cita-estado")).to_have_text("Cita cancelada")
    expect(campo("#cita-nueva")).to_have_count(0)


@pytest.mark.parametrize("guardada", [False, True])
def test_a11_recuperar_tras_recarga(pagina, client, negocio, fecha_futura, sql, monkeypatch, guardada):
    """Interrumpe la red antes o después del commit y reabre la misma pestaña."""
    monkeypatch.setenv("COTIZACION_SECRET", "clave-local-de-cotizacion-solo-para-estos-ensayos")
    slug = negocio["slug"]
    ruta = f"/publico/{slug}"
    envios = []
    consultas = []
    sin_red = True

    def agendar(route):
        envios.append(route.request.post_data_json)
        if len(envios) == 1:
            if guardada:
                assert client.post(ruta + "/agendar", json=envios[0]).status_code == 200
            return route.abort()
        return route.fallback()

    def consultar(route):
        consultas.append(route.request.post_data_json)
        return route.abort() if sin_red else route.fallback()

    pagina.route("**/agendar", agendar)
    pagina.route("**/consultar-intento", consultar)
    pagina.goto(SITIO + "/cita.html?n=" + slug)
    campo = pagina.locator
    campo(f'[data-accion="elegir-servicio"][data-id="{negocio["corte"]}"]').click()
    campo("#lista-prestadores button").first.click()
    campo(f'#tira-dias [data-fecha="{fecha_futura}"]').click()
    campo('#lista-horas [data-hora="11:00"]').click()
    campo("#cli-nombre").fill("Ana")
    campo("#cli-telefono").fill("2281112233")
    campo("#btn-confirmar").evaluate("b => { b.click(); b.click(); }")
    expect(campo("#msg-error")).to_contain_text("comprobar")
    assert len(envios) == len(consultas) == 1
    # También falla la primera lectura del catálogo. El botón reintenta sin navegar.
    pagina.route("**" + ruta, lambda route: route.abort(), times=1)
    pagina.reload()
    expect(campo("#btn-recuperar")).to_be_visible()
    expect(campo("#vista-agendar")).to_be_visible()
    pagina.evaluate("window.mismaPagina = true")
    campo("#btn-recuperar").click()
    expect(campo("#lista-servicios button").first).to_be_visible()
    expect(campo("#btn-recuperar")).to_be_visible()
    assert pagina.evaluate("window.mismaPagina")
    expect(campo("#vista-agendar")).to_be_visible()
    assert len(envios) == 1
    sin_red = False
    campo("#btn-recuperar").evaluate("b => { b.click(); b.click(); }")
    expect(campo("#listo-resumen")).to_contain_text("Ana")
    assert len(envios) == (1 if guardada else 2)
    assert envios[-1] == envios[0]
    assert consultas == [{"intento_id": envios[0]["intento_id"]}] * 3
    assert pagina.evaluate("slug => sessionStorage.getItem('reserva:' + slug)", slug) is None
    assert len(sql("SELECT id FROM citas WHERE negocio_id=%s", (negocio["id"],))) == 1


def test_a15_recuperacion_movil(pagina, negocio, dueno, sql, monkeypatch):
    from test_bloque4 import correo_falso
    enviados = correo_falso(monkeypatch)
    email = sql("SELECT email FROM usuarios WHERE id=%s", (dueno["id_usuario"],), uno=True)["email"]
    pagina.goto(SITIO + "/cuenta/recuperar.html")
    campo = pagina.locator
    campo("#correo").fill(email)
    campo("#recuperar button").click()
    expect(campo("#mensaje")).to_contain_text("recibirás")
    token = enviados[0]["text"].split("#token=")[1].split()[0]
    pagina.goto(SITIO + "/cuenta/recuperar.html#token=" + token)
    pagina.reload()
    expect(campo("#nueva")).to_be_visible()
    assert token not in pagina.url
    for nombre in ("nueva", "repetir"):
        campo("#" + nombre).fill("prueba-1234")
    campo("#recuperar button").click()
    expect(campo("#mensaje")).to_contain_text("guardada")


def test_a10_configurar_y_entrar_con_respaldo(pagina, crear_usuario, sql, monkeypatch):
    import auth
    import base64
    import time
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives.hashes import SHA1
    from cryptography.hazmat.primitives.twofactor.totp import TOTP
    monkeypatch.setenv("ADMIN_TOTP_KEY", Fernet.generate_key().decode())
    usuario = crear_usuario(None, "admin")
    password = "clave-de-prueba"
    sql("UPDATE usuarios SET password_hash=%s WHERE id=%s", (auth.pwd_context.hash(password), usuario["id_usuario"]))
    email = sql("SELECT email FROM usuarios WHERE id=%s", (usuario["id_usuario"],), uno=True)["email"]
    pagina.goto(SITIO + "/admin.html")
    campo = pagina.locator
    campo("#login-email").fill(email)
    campo("#login-pass").fill(password)
    campo("#btn-login").click()
    campo('[data-admin-click="abrir-factor"]').click()
    campo("#factor-password").fill(password)
    campo("#factor-boton").click()
    expect(campo("#factor-copias")).to_be_visible()
    respaldo = campo("#factor-copias").input_value().split()[0]
    app = TOTP(base64.b32decode(campo("#factor-secreto").inner_text()), 6, SHA1(), 30)
    campo("#factor-guardados").check()
    campo("#factor-codigo").fill(app.generate(int(time.time())).decode())
    campo("#factor-boton").click()
    expect(campo("#login-msg")).to_contain_text("Segundo factor activo")
    assert campo("#factor-copias").input_value() == ""
    campo("#login-pass").fill(password)
    campo("#login-codigo").fill(respaldo)
    campo("#btn-login").click()
    expect(campo("#pantalla-login")).to_be_hidden()
    assert pagina.evaluate("!localStorage.citas_admin_token && !sessionStorage.citas_admin_token")
    pagina.reload()
    expect(campo("#pantalla-login")).to_be_visible()


def test_a14_prueba_efimera(pagina, negocio, fecha_futura, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv("COTIZACION_SECRET", "clave-local-de-cotizacion-solo-para-estos-ensayos")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "publica")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "privada")
    def verificar(url, **kwargs):
        assert kwargs["data"]["response"] == "efimera"
        return SimpleNamespace(status_code=200, json=lambda: dict(success=True, hostname="citas.sancodex.com", action="reservar"))
    monkeypatch.setattr("proteccion_reservas.requests.post", verificar)
    pagina.route("https://challenges.cloudflare.com/**", lambda route: route.fulfill(
        content_type="application/javascript", body="""window.turnstile = {
            render(zona, config) {
                if (config.sitekey !== "publica" || config.action !== "reservar") throw Error();
                const boton = document.createElement("button");
                boton.textContent = "Verificar";
                boton.onclick = () => config.callback("efimera");
                zona.append(boton);
                return "prueba";
            }, remove() {}
        };"""))
    pagina.goto(SITIO + "/cita.html?n=" + negocio["slug"])
    campo = pagina.locator
    campo(f'[data-accion="elegir-servicio"][data-id="{negocio["corte"]}"]').click()
    campo("#lista-prestadores button").first.click()
    campo(f'#tira-dias [data-fecha="{fecha_futura}"]').click()
    campo('#lista-horas [data-hora="11:00"]').click()
    campo("#cli-nombre").fill("Ana")
    campo("#cli-telefono").fill("2281112233")
    campo("#btn-confirmar").click()
    campo("#paso-datos #verificacion-confirmar:has(+ #btn-confirmar) button").click()
    expect(campo("#listo-resumen")).to_contain_text("Ana")
    assert pagina.evaluate("!JSON.stringify(sessionStorage).includes('efimera')")


@pytest.mark.parametrize("resultado", ["valida", "401", "sin_red", "demora"])
def test_arranque_con_yo_demorado(pagina, dueno, resultado):
    _sesion(pagina, "citas_token", dueno)
    token = pagina.evaluate("localStorage.citas_token")
    pagina.evaluate("localStorage.setItem('citas_pantalla', 'servicios')")
    pagina.clock.install()
    # Observar desde el primer nodo, antes de que se ejecute el inicio del panel.
    pagina.add_init_script("""(() => {
        window.loginExpuesto = false;
        const observar = new MutationObserver(registros => {
            const login = document.getElementById("pantalla-login");
            if (!login) return;
            if (!login.classList.contains("oculto") || registros.some(r =>
                r.target === login && r.oldValue && !r.oldValue.split(" ").includes("oculto"))) {
                window.loginExpuesto = true;
                observar.disconnect();
            }
        });
        observar.observe(document, {subtree:true, childList:true, attributeFilter:["class"], attributeOldValue:true});
    })()""")
    pendientes = []

    def demorar_primera(route):
        if route.request.method == "GET" and not pendientes:
            pendientes.append(route)
            return
        route.fallback()

    pagina.route("**/yo", demorar_primera)
    with pagina.expect_request(lambda r: r.method == "GET" and urlsplit(r.url).path == "/yo"):
        pagina.goto(SITIO + "/panel.html")
    campo = pagina.locator
    arranque = campo("#pantalla-arranque")
    login = campo("#pantalla-login")
    expect(arranque).to_be_visible()
    expect(arranque).to_have_css("background-color", "rgb(16, 36, 63)")
    expect(arranque.get_by_role("img", name="Agenda Ya")).to_be_visible()
    expect(login).to_be_hidden()
    assert not pagina.evaluate("loginExpuesto")

    if resultado == "401":
        pendientes[0].fulfill(status=401, headers={"Access-Control-Allow-Origin": SITIO}, json={})
        expect(login).to_be_visible()
        expect(arranque).to_be_hidden()
        expect(campo("#pantalla-error")).to_be_hidden()
        assert pagina.evaluate("localStorage.getItem('citas_token')") is None
        return
    if resultado == "valida":
        pendientes[0].fallback()
    else:
        if resultado == "demora":
            pagina.clock.fast_forward(20_100)
            expect(campo("#error-msg")).to_contain_text("tardó demasiado")
        else:
            pendientes[0].abort()
        expect(campo("#pantalla-error")).to_be_visible()
        expect(arranque).to_be_hidden()
        assert pagina.evaluate("localStorage.citas_token") == token
        campo('[data-panel-click="reintentar"]').click()
    expect(campo("#pantalla-servicios")).to_be_visible()
    expect(arranque).to_be_hidden()
    expect(login).to_be_hidden()
    assert not pagina.evaluate("loginExpuesto")
    assert pagina.evaluate("localStorage.citas_token") == token


def test_m07_reintentar_lectura_de_agenda_con_aviso(pagina, client, negocio, dueno, fecha_futura, monkeypatch):
    from test_bloque5 import reserva
    monkeypatch.setenv("RESERVAS_UMBRAL", "1")
    assert client.post(f"/publico/{negocio['slug']}/agendar", json=reserva(negocio, fecha_futura)).status_code == 200
    _sesion(pagina, "citas_token", dueno)
    lecturas = []

    def interrumpir(route):
        if route.request.method == "GET":
            lecturas.append(route.request.url)
            if len(lecturas) == 1:
                return route.fulfill(status=503, json={}, headers={
                    "Access-Control-Allow-Origin": SITIO, "Access-Control-Expose-Headers": "Retry-After",
                    "Retry-After": "2"})
        return route.fallback()

    pagina.route("**/yo", interrumpir)
    pagina.clock.install()
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#error-msg")).to_contain_text("2 segundos")
    reintentar = pagina.locator('[data-panel-click="reintentar"]')
    reintentar.click()
    expect(reintentar).to_be_visible()
    assert len(lecturas) == 1
    pagina.clock.fast_forward(2100)
    reintentar.click()
    expect(pagina.locator("#agenda-volumen")).to_contain_text("Volumen inusual")
    assert len(lecturas) == 2


def test_a03_ensayo_y_publicacion(pagina, dueno, negocio, sql, fecha_futura, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-local-de-cotizacion-solo-para-estos-ensayos")
    sql("UPDATE negocios SET publicado=0 WHERE id=%s", (negocio["id"],))
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    guia = pagina.locator("#onboarding-panel")
    expect(guia).to_be_visible()
    guia.get_by_text("Publicar página").click()
    expect(guia.get_by_role("alert")).to_contain_text("cuatro")
    guia.get_by_text("Ensayar reserva").click()
    pagina.locator(f'#cit-dias [data-fecha="{fecha_futura}"]').click()
    pagina.locator('#cit-horas [data-hora="11:00"]').click()
    pagina.get_by_text("Probar sin guardar").click()
    expect(pagina.locator("#cit-msg")).to_contain_text("No se guardó")
    assert not sql("SELECT id FROM citas WHERE negocio_id=%s", (negocio["id"],))
    pagina.keyboard.press("Escape")
    for control in guia.get_by_role("checkbox").all():
        control.check()
    guia.get_by_text("Publicar página").click()
    expect(pagina.locator("#enlace-url")).to_be_visible()
    pagina.reload()
    expect(pagina.locator("#enlace-url")).to_be_visible()


def test_m16_renovar_en_panel(pagina, dueno, negocio, sql):
    from disponibilidad import ahora_mx
    hoy = ahora_mx().date()
    sql("UPDATE negocios SET vence_el=%s WHERE id=%s", (hoy, negocio["id"]))
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    aviso = pagina.locator("#aviso-suscripcion")
    expect(aviso).to_contain_text(hoy.strftime("%d/%m/%Y"))
    expect(aviso).to_contain_text("$379 MXN")
    assert aviso.locator("a").get_attribute("href").startswith("https://wa.me/527718889377?")
    expect(pagina.locator("#nav-nueva:visible, .agenda-crear:visible").first).to_be_visible()


def test_m17_precios_y_acciones(pagina):
    pagina.goto(SITIO + "/index.html")
    expect(pagina.locator("#fundador")).to_be_visible()
    expect(pagina.locator(".tarifas strong")).to_have_text(["$199", "$279", "$379"])
    for accion in ("probar", "demo"):
        boton = pagina.locator(f'.portada [data-clic="{accion}"]')
        boton.evaluate("a => a.addEventListener('click', e => e.preventDefault())")
        with pagina.expect_request("**/comercial/clic/" + accion) as clic:
            boton.click()
        assert clic.value.method == "POST" and not clic.value.post_data
        assert not {"cookie", "referer", "authorization"}.intersection(clic.value.headers)


def test_b01_buscar_y_cobrar(pagina, negocio, crear_usuario, sql):
    admin = crear_usuario(None, "admin")
    pagina.goto(SITIO + "/admin.html")
    pagina.evaluate("token => { tokenAdmin = token; return cargarNegocios(); }",
                    admin["headers"]["Authorization"].split()[1])
    pagina.locator("#buscar-negocio").fill(negocio["slug"])
    pagina.get_by_role("button", name="Buscar", exact=True).click()
    boton = pagina.locator(f'[data-admin-action="abrir-vence"][data-id="{negocio["id"]}"]')
    boton.click()
    pagina.locator("#cobro-nivel").select_option("equipo")
    pagina.locator("#cobro-ref").fill(f"ENSAYO-{negocio['id']}")
    pagina.locator("#cobro-metodo").select_option("mercado_pago")
    pagina.locator("#cobro-aceptacion").fill("ACEPTA-1")
    pagina.locator("#cobro-importe").fill("279")
    pagina.get_by_text("Revisar cobro").click()
    pagina.locator("dialog.decision").get_by_text("Registrar cobro", exact=True).click()
    expect(pagina.locator("#cobro-msg")).to_contain_text("Recibo #")
    expect(pagina.locator("#cobro-msg")).to_contain_text("No es CFDI")
    expect(pagina.locator("#lista")).to_contain_text("Equipo 2/3")
    assert sql("SELECT importe FROM cobros WHERE negocio_id=%s", (negocio["id"],), uno=True)["importe"] == 279


def test_m28_accesibilidad(pagina, negocio, dueno, fecha_futura, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "x" * 40)
    import json
    base = json.loads((WEB.parent / "tests/accesibilidad.json").read_text())
    nuevas = {}

    def revisar(vista):
        pagina.add_script_tag(path=str(WEB.parent / "node_modules/axe-core/axe.min.js"))
        hallazgos = pagina.evaluate("""async () => {
            const {violations} = await axe.run(document, {
                runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa'] },
                resultTypes: ['violations']
            });
            return violations.flatMap(v => v.nodes.map(n => v.id + ' ' + n.target.join(' ')));
        }""")
        for caso in hallazgos:
            if caso not in base.get(vista, []):
                nuevas.setdefault(vista, []).append(caso)

    pagina.goto(SITIO + "/panel.html")
    pagina.evaluate("mostrarRegistro('simulado')")
    pagina.keyboard.press("Tab")
    expect(pagina.locator("#registro-negocio a").first).to_be_focused()
    pagina.keyboard.press("Tab")
    expect(pagina.locator('#registro-negocio a[href*="/cuenta/condiciones-"]')).to_be_focused()
    pagina.keyboard.press("Tab")
    expect(pagina.locator("#registro-nombre")).to_be_focused()
    revisar("registro")
    pagina.goto(SITIO + "/cita.html?n=" + negocio["slug"])
    pagina.locator(f'[data-accion="elegir-servicio"][data-id="{negocio["corte"]}"]').click()
    pagina.locator("#lista-prestadores button").first.click()
    pagina.locator(f'#tira-dias [data-fecha="{fecha_futura}"]').click()
    pagina.locator('#lista-horas [data-hora="11:00"]').click()
    expect(pagina.locator("#cli-nombre")).to_be_visible()
    revisar("reserva")
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#agenda-prestador option")).to_have_count(3)
    revisar("panel")
    assert not nuevas, json.dumps(nuevas)


def test_m09_telefono_y_negocio_en_dias_distintos(pagina, negocio, dueno, sql):
    from zonas import ZONAS
    from datetime import datetime, timezone
    pagina.clock.set_fixed_time(datetime(2030, 1, 5, 6, 30, tzinfo=timezone.utc))
    sql("UPDATE negocios SET zona_horaria='America/Tijuana' WHERE id=%s", (negocio["id"],))
    pagina.goto(SITIO + "/cita.html?n=" + negocio["slug"])
    expect(pagina.locator("#zona-negocio")).to_contain_text("Baja California")
    assert pagina.evaluate("hoyMX()") == "2030-01-04"
    for nombre in ZONAS:
        assert pagina.evaluate("s => new Intl.DateTimeFormat('es', {timeZone: zonaReloj(s)}).format(new Date())", nombre)
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#agenda-fecha")).to_have_value("2030-01-04")
    expect(pagina.locator("#zona-agenda")).to_have_text("Hora · Tijuana")
    pagina.evaluate("irA('apariencia')")
    pagina.locator("#ap-zona").select_option("America/Cancun")
    pagina.locator('[data-panel-click="cambiar-zona"]').click()
    expect(pagina.locator("#ap-zona-msg")).to_contain_text("Zona guardada")
    pagina.evaluate("irA('agenda')")
    expect(pagina.locator("#agenda-fecha")).to_have_value("2030-01-05")


def test_m23_revision_manual(pagina, negocio, crear_usuario, sql):
    from datetime import timedelta
    from disponibilidad import ahora_mx
    sql("UPDATE negocios SET plan='prueba', vence_el=%s WHERE id=%s",
        (ahora_mx().date() - timedelta(days=90), negocio["id"]))
    admin = crear_usuario(None, "admin")
    pagina.goto(SITIO + "/admin.html")
    pagina.evaluate("token => { tokenAdmin = token; return cargarNegocios(); }",
                    admin["headers"]["Authorization"].split()[1])
    expect(pagina.locator("#revision-datos")).to_contain_text("Nada se borra automáticamente")
    pagina.locator("#buscar-negocio").fill(negocio["slug"])
    pagina.locator("#filtro-estado").select_option("revision")
    pagina.get_by_role("button", name="Buscar", exact=True).click()
    expect(pagina.locator("#lista")).to_contain_text("90 días")
    assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert sql("SELECT activo FROM negocios WHERE id=%s", (negocio["id"],), uno=True)["activo"]


def test_a07_condiciones_independientes_y_version_nueva(pagina, dueno, monkeypatch):
    import suscripciones
    for tema in ("dark", "light"):
        pagina.emulate_media(color_scheme=tema)
        pagina.goto(SITIO + "/privacidad.html")
        pagina.locator("#condiciones a").click()
        expect(pagina.locator("h1")).to_have_text("Condiciones del servicio")
        expect(pagina.locator("body")).to_contain_text(suscripciones.CONDICIONES)
        assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
    monkeypatch.setattr(suscripciones, "CONDICIONES", "version-simulada")
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    aviso = pagina.locator("#aviso-condiciones")
    expect(aviso).to_contain_text("version-simulada")
    aviso.locator("button").click()
    expect(aviso).to_be_hidden()
    pagina.reload()
    expect(pagina.locator("#agenda-prestador option")).to_have_count(3)
    expect(aviso).to_be_hidden()


def test_resumen_desde_mas(pagina, dueno, negocio, sql):
    from disponibilidad import ahora_mx
    from test_resumen import insertar

    hoy = ahora_mx().date()
    insertar(sql, negocio, hoy, precio="320.50", nombre="Corte <Fade>")
    insertar(sql, negocio, hoy, "activa", 210, persona="mario")
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#agenda-prestador option")).to_have_count(3)
    if pagina.locator("#nav-mas").is_visible():
        pagina.locator("#nav-mas").click()
    pagina.locator("#menu-resumen").click()
    resumen = pagina.locator("#resumen-contenido")
    expect(resumen.locator(".resumen-ventas")).to_contain_text("$320.50")
    expect(resumen.locator(".resumen-pendientes")).to_contain_text("$210")
    expect(resumen.locator(".resumen-pendientes")).to_contain_text("1 cita activa")
    expect(resumen.locator("h2").first).to_have_text("Por barbero")
    expect(resumen.locator("tbody tr")).to_have_count(2)
    expect(resumen.locator("li span")).to_have_text("Corte <Fade>")
    sql("UPDATE negocios SET tipo='unas' WHERE id=%s", (negocio["id"],))
    pagina.evaluate("document.body.dataset.theme='dark'")
    for periodo in ("semana", "mes", "hoy"):
        boton = pagina.locator(f'.resumen-periodos [data-periodo="{periodo}"]')
        boton.click()
        expect(boton).to_have_attribute("aria-pressed", "true")
        expect(resumen.locator(".resumen-ventas")).to_contain_text("$320.50")
        expect(resumen.locator(".resumen-pendientes")).to_have_count(int(periodo == "hoy"))
        assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if periodo == "semana":
            expect(resumen.locator("h2").first).to_have_text("Por profesional")
            sql("UPDATE prestadores SET activo=0 WHERE id=%s", (negocio["mario"],))
        else:
            expect(resumen.locator("table")).to_have_count(0)


def test_editor_logo_y_color_del_icono(pagina, dueno, negocio, client):
    import io
    from PIL import Image

    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    campo = pagina.locator
    expect(campo("#pantalla-agenda")).to_be_visible()
    pagina.evaluate('irA("apariencia")')
    expect(campo("#btn-guardar-apariencia")).to_be_enabled()
    campo('[data-seccion="imagenes"]').click()
    foto = Image.new("RGB", (512, 1536), (10, 30, 50))
    foto.paste((40, 80, 120), (0, 0, 512, 512))
    datos = io.BytesIO()
    foto.save(datos, "PNG")
    archivo = {"name": "foto.png", "mimeType": "image/png", "buffer": datos.getvalue()}
    entrada = campo("#ap-logo-archivo")
    editor = campo("#ap-editor-logo")
    recorte = campo("#ap-recorte")
    ruta = f"/publico/{negocio['slug']}/icono/512?maskable=true"
    pixel = "c => Array.from(c.getContext('2d').getImageData(256,256,1,1).data)"
    entrada.set_input_files(archivo)
    expect(editor).to_be_visible()
    assert editor.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert recorte.evaluate(pixel) == [10, 30, 50, 255]
    pagina.keyboard.press("Escape")
    expect(entrada).to_be_enabled()
    assert client.get(ruta).status_code == 404

    pagina.evaluate("alternarTemaPanel()")
    entrada.set_input_files(archivo)
    expect(editor).to_be_visible()
    campo("#ap-zoom").press("End")
    expect(campo("#ap-zoom-valor")).to_have_text("400%")
    campo("#ap-reiniciar").click()
    expect(campo("#ap-zoom-valor")).to_have_text("100%")
    caja = recorte.bounding_box()
    x, y = caja["x"] + caja["width"] / 2, caja["y"] + 10
    hasta = y + caja["height"] - 20
    if pagina.viewport_size["width"] == 360:
        tactil = pagina.context.new_cdp_session(pagina)
        for tipo, puntos in (("touchStart", [{"x": x, "y": y}]),
                             ("touchMove", [{"x": x, "y": hasta}]), ("touchEnd", [])):
            tactil.send("Input.dispatchTouchEvent", {"type": tipo, "touchPoints": puntos})
        tactil.detach()
    else:
        pagina.mouse.move(x, y)
        pagina.mouse.down()
        pagina.mouse.move(x, hasta, steps=4)
        pagina.mouse.up()
    assert recorte.evaluate(pixel) == [40, 80, 120, 255]
    campo("#ap-brillo").press("End")
    expect(campo("#ap-brillo-valor")).to_have_text("140%")
    assert recorte.evaluate(pixel) == [56, 112, 168, 255]
    assert client.get(ruta).status_code == 404
    with pagina.expect_response(lambda r: r.request.method == "PUT" and urlsplit(r.url).path == "/panel/imagen/logo") as subida:
        editor.get_by_role("button", name="Guardar logo").click()
    assert subida.value.ok
    expect(campo("#toast")).to_have_text("Imagen guardada")
    expect(editor).to_be_hidden()
    assert "icono=2" in campo("#icono-apple").get_attribute("href")
    with Image.open(io.BytesIO(client.get(ruta).content)) as icono:
        assert icono.size == (512, 512)
        assert icono.getpixel((256, 256)) == (56, 112, 168)
        assert icono.getpixel((0, 0)) == (56, 112, 168)

    # Volver a abrir el editor y cancelar conserva el archivo anterior.
    antes = client.get(ruta).content
    entrada.set_input_files(archivo)
    expect(campo("#ap-brillo-valor")).to_have_text("100%")
    editor.get_by_role("button", name="Cancelar").click()
    expect(entrada).to_be_enabled()
    assert client.get(ruta).content == antes

    # La portada conserva su proporción y se guarda sin abrir el editor de logo.
    campo("#ap-portada-archivo").set_input_files(archivo)
    expect(campo("#ap-portada-vista")).to_be_visible()
    expect(editor).to_be_hidden()
    with Image.open(io.BytesIO(client.get(f"/publico/{negocio['slug']}/imagen/portada").content)) as portada:
        assert portada.size == (360, 1080)


def test_agenda_estados_concurrentes_y_respuesta_perdida(pagina, dueno, negocio, sql):
    from datetime import timedelta
    from disponibilidad import ahora_mx
    from test_resumen import insertar

    ayer = ahora_mx().date() - timedelta(days=1)
    a, b, c = [insertar(sql, negocio, ayer, "activa", hora=h) for h in ("09:00", "10:00", "11:00")]
    insertar(sql, negocio, ayer, hora="12:00")
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    campo = pagina.locator
    expect(campo("#agenda-prestador option")).to_have_count(3)
    campo("#agenda-fecha").fill(ayer.isoformat())
    historial = campo(".agenda-historial")
    historial.locator("summary").click()
    tarjeta = lambda id: campo(f'[data-cita-id="{id}"]')
    tarjeta(c).get_by_role("button", name="Más").click()
    pagina.evaluate("""([a,b,c]) => {
        window.original = document.querySelector('[data-cita-id="' + c + '"]');
        window.escrituras = 0;
        window.sinLectura = false;
        const originalApi = api;
        api = async (ruta, metodo, datos) => {
            if (ruta.startsWith("/panel/agenda?") && sinLectura) throw new Error("Sin conexión");
            if (ruta.endsWith("/estado")) {
                escrituras++;
                if (ruta === '/panel/citas/' + a + '/estado') {
                    await new Promise(resolve => window.rechazar = resolve);
                    throw new Error("Rechazo de prueba");
                }
                await originalApi(ruta, metodo, datos);
                if (ruta === '/panel/citas/' + c + '/estado') {
                    window.sinLectura = true;
                    throw Object.assign(new Error("Respuesta perdida"), {incierto: true});
                }
                return {estado:datos.estado};
            }
            return originalApi(ruta, metodo, datos);
        };
        window.parpadeo = false;
        new MutationObserver(ms => {
            for (const m of ms) for (const n of m.addedNodes) {
                if (n.textContent.includes("Cargando…")) window.parpadeo = true;
            }
        }).observe(document.querySelector("#agenda-lista"), {childList:true, subtree:true});
        window.desplazamiento = scrollY;
        cambiarEstadoCita(a, "completada");
        cambiarEstadoCita(a, "no_llego");
    }""", [a, b, c])
    assert pagina.evaluate("escrituras === 1 && scrollY === desplazamiento")
    expect(historial.locator(f'[data-cita-id="{a}"]')).to_contain_text("Guardando")
    expect(tarjeta(a).locator("button")).to_have_count(0)
    expect(campo(".agenda-metrica strong").last).to_have_text("2")
    expect(tarjeta(b).get_by_role("button", name="Completar")).to_be_enabled()
    pagina.evaluate("actualizarAgenda()")
    expect(tarjeta(a)).to_contain_text("Guardando")
    pagina.evaluate("id => { cambiarEstadoCita(id, 'no_llego'); }", b)
    pagina.locator("dialog.decision").get_by_text("Marcar inasistencia").click()
    expect(tarjeta(b)).to_contain_text("No llegó")
    pagina.evaluate("rechazar()")
    expect(tarjeta(a).get_by_role("button", name="Completar")).to_be_visible()
    expect(tarjeta(b)).to_contain_text("No llegó")
    expect(historial).to_have_attribute("open", "")
    assert pagina.evaluate("original.isConnected && original.querySelector('[aria-expanded=true]') !== null")
    pagina.evaluate("id => cambiarEstadoCita(id, 'completada')", c)
    expect(tarjeta(c)).to_contain_text("Por verificar")
    expect(campo("#agenda-desactualizada")).to_be_visible()
    pagina.evaluate("sinLectura = false; actualizarAgenda()")
    expect(tarjeta(c)).to_contain_text("Completada")
    expect(campo("#agenda-progreso")).to_be_empty()
    assert pagina.evaluate("!parpadeo && escrituras === 3")


def test_agenda_crear_y_mover_sin_esperar_otra_lectura(pagina, dueno, negocio, fecha_futura, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-local-de-cotizacion-solo-para-estos-ensayos")

    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    campo = pagina.locator
    expect(campo("#agenda-prestador option")).to_have_count(3)
    campo("#agenda-fecha").fill(fecha_futura)
    pagina.wait_for_function("f => sesionCachePanel.vistaAgenda === f + '/'", arg=fecha_futura)
    pagina.evaluate("""() => {
        const original = api;
        window.lecturas = [];
        window.guardados = 0;
        api = async (ruta, metodo, datos) => {
            if (ruta.startsWith("/panel/agenda?")) {
                const respuesta = await original(ruta, metodo, datos);
                await new Promise(resolve => lecturas.push(resolve));
                return respuesta;
            }
            if (ruta === "/panel/citas" || ruta.endsWith("/reprogramar")) {
                guardados++;
                await new Promise(resolve => window.guardar = resolve);
            }
            return original(ruta, metodo, datos);
        };
    }""")
    pagina.evaluate("s => abrirNuevaCita(s)", {"servicio": negocio["combo"], "prestador": negocio["luis"]})
    campo("#cit-nombre").fill("Ana")
    boton = campo("#btn-guardar-cita")
    for n, hora in enumerate(("10:00", "13:00"), 1):
        if n == 2:
            campo('[data-panel-action="agenda-mover-cita"]').click()
        campo(f'#cit-horas [data-hora="{hora}"]').click()
        boton.click()
        expect(boton).to_have_text("Guardando…")
        expect(boton).to_be_disabled()
        pagina.evaluate("guardarCita()")
        assert pagina.evaluate("guardados") == n
        pagina.evaluate("guardar()")
        expect(campo("#modal-cita")).to_be_hidden()
        expect(campo("#agenda-lista .tarjeta")).to_have_count(1)
        expect(campo("#agenda-lista")).to_contain_text("Ana")
        assert pagina.evaluate("_citasAgenda[0].hora_inicio") == hora
        pagina.wait_for_function("n => lecturas.length >= n", arg=n)
    # La primera lectura contiene la hora anterior y llega al final.
    pagina.evaluate("lecturas.reverse().forEach(soltar => soltar())")
    assert pagina.evaluate("_citasAgenda[0].hora_inicio") == "13:00"
    assert pagina.evaluate("_citasAgenda[0].version") == 1
    assert len(sql("SELECT id FROM citas WHERE negocio_id=%s", (negocio["id"],))) == 1


def test_agenda_verificar_alta_y_cambiar_dia_durante_cancelacion(pagina, dueno, negocio, fecha_futura, sql, monkeypatch):
    monkeypatch.setenv("COTIZACION_SECRET", "clave-local-de-cotizacion-solo-para-estos-ensayos")
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    campo = pagina.locator
    expect(campo("#agenda-prestador option")).to_have_count(3)
    campo("#agenda-fecha").fill(fecha_futura)
    pagina.wait_for_function("f => sesionCachePanel.vistaAgenda === f + '/'", arg=fecha_futura)
    pagina.evaluate("""() => {
        const original = api;
        window.altas = 0;
        window.sinRed = false;
        api = async (ruta, metodo, datos) => {
            if (ruta === "/panel/citas") {
                altas++;
                await original(ruta, metodo, datos);
                sinRed = true;
                throw Object.assign(new Error("Se perdió la respuesta"), {incierto:true});
            }
            if (sinRed) throw new Error("Sin conexión");
            if (ruta.endsWith("/estado")) await new Promise(resolve => window.cancelar = resolve);
            return original(ruta, metodo, datos);
        };
    }""")
    pagina.evaluate("s => abrirNuevaCita(s)", {"servicio": negocio["corte"], "prestador": negocio["luis"]})
    campo("#cit-nombre").fill("Ana")
    campo("#cit-telefono").fill("2281112233")
    campo('#cit-horas [data-hora="11:00"]').click()
    boton = campo("#btn-guardar-cita")
    boton.click()
    expect(boton).to_have_text("Verificar en agenda")
    pagina.evaluate("sinRed = false")
    boton.click()
    expect(campo("#modal-cita")).to_be_hidden()
    expect(campo("#agenda-lista .tarjeta")).to_have_count(1)
    assert pagina.evaluate("altas") == 1
    campo('[data-panel-action="agenda-ver-mas"]').click()
    campo('[data-panel-action="agenda-cancelar"]').click()
    pagina.locator("dialog.decision").get_by_text("Cancelar cita", exact=True).click()
    expect(campo(".agenda-historial")).to_contain_text("Guardando")
    campo('[data-panel-click="dia-siguiente"]').click()
    expect(campo("#agenda-lista")).to_contain_text("No hay citas")
    seleccion = campo("#agenda-fecha").input_value()
    pagina.evaluate("cancelar()")
    expect(campo("#toast")).to_contain_text("Cita cancelada")
    expect(campo("#agenda-fecha")).to_have_value(seleccion)
    expect(campo("#agenda-lista")).to_contain_text("No hay citas")
    expect(campo("#modal-avisar")).to_be_hidden()
    assert sql("SELECT estado FROM citas WHERE negocio_id=%s", (negocio["id"],)) == [{"estado": "cancelada"}]


def test_agenda_recupera_primera_lectura_fallida(pagina, dueno, negocio, sql):
    from disponibilidad import ahora_mx
    from test_resumen import insertar

    cita = insertar(sql, negocio, ahora_mx().date(), "activa")
    _sesion(pagina, "citas_token", dueno)
    ruta = "**/panel/agenda?**"
    pagina.route(ruta, lambda r: r.abort("internetdisconnected"))
    pagina.goto(SITIO + "/panel.html")
    lista = pagina.locator("#agenda-lista")
    reintentar = lista.get_by_role("button", name="Reintentar")
    expect(reintentar).to_be_visible()

    pagina.unroute(ruta)
    pagina.evaluate("actualizarAgenda()")
    expect(lista.locator(f'[data-cita-id="{cita}"]')).to_be_visible()
    expect(reintentar).to_have_count(0)


def test_doble_toque_dia_libre(pagina, dueno, negocio, fecha_futura, sql):
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    pagina.wait_for_function("document.body.dataset.pantalla === 'agenda'")
    pagina.evaluate("irA('bloqueos')")
    pagina.locator("#bloq-prestador").select_option(str(negocio["luis"]))
    pagina.locator("#bloq-dia").fill(fecha_futura)
    pagina.locator('[data-panel-click="bloqueo-dia"]').click()
    guardar = pagina.locator('[data-panel-click="crear-bloqueo"]')
    pagina.evaluate("""() => {
        const original = api;
        window.envios = 0;
        api = async (ruta, metodo, datos) => {
            if (ruta.startsWith("/panel/bloqueos") && ["POST", "DELETE"].includes(metodo)) {
                envios++;
                await new Promise(resolve => window.continuar = resolve);
            }
            return original(ruta, metodo, datos);
        };
    }""")
    guardar.evaluate("b => { b.click(); b.click(); crearBloqueo(); }")
    expect(guardar).to_be_disabled()
    expect(guardar).to_have_text("Guardando…")
    assert pagina.evaluate("envios") == 1
    pagina.evaluate("continuar()")
    quitar = pagina.locator('[data-panel-action="bloqueo-quitar"]')
    expect(quitar).to_have_count(1)
    expect(guardar).to_be_enabled()
    expect(guardar).to_have_text("Guardar día libre")
    consulta = "SELECT id FROM bloqueos WHERE prestador_id = %s"
    assert len(sql(consulta, (negocio["luis"],))) == 1
    quitar.evaluate("b => { b.click(); b.click(); }")
    pagina.locator("dialog.decision[open] .decision-accion").evaluate("b => { b.click(); b.click(); }")
    expect(quitar).to_be_disabled()
    expect(quitar).to_have_text("Guardando…")
    assert pagina.evaluate("envios") == 2
    pagina.evaluate("continuar()")
    expect(quitar).to_have_count(0)
    assert not sql(consulta, (negocio["luis"],))


def test_enlace_renovado_al_cambiar_pantalla(pagina, dueno, client, negocio, fecha_futura):
    from test_bloque5 import reserva
    anterior = client.post(f"/publico/{negocio['slug']}/agendar", json=reserva(negocio, fecha_futura)).json()["token"]
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#agenda-prestador option")).to_have_count(3)
    pagina.locator("#agenda-fecha").fill(fecha_futura)
    pagina.locator("[data-cita-id]").get_by_role("button", name="Más").click()
    pagina.get_by_text("Renovar enlace", exact=True).click()
    # Detener la entrega al panel después de invalidar el enlace anterior.
    pagina.evaluate("""() => {
        const enviar = api;
        api = async (...args) => {
            const r = await enviar(...args);
            if (args[0].endsWith('/renovar-enlace')) await new Promise(ok => window.entregar = ok);
            return r;
        };
    }""")
    pagina.get_by_role("button", name="Generar enlace").click()
    pagina.wait_for_function("!!window.entregar")
    pagina.evaluate("irA('servicios')")
    pagina.evaluate("entregar()")
    campo = pagina.get_by_role("textbox", name="Enlace privado")
    expect(campo).to_be_visible()
    token = campo.input_value().split("#t=")[1]
    assert token != anterior and client.get(f"/cita/{token}").status_code == 200
    expect(pagina.get_by_role("button", name="Copiar", exact=True)).to_be_visible()
    pagina.keyboard.press("Escape")
    expect(pagina.locator("#pantalla-servicios")).to_be_visible()


def _admin_con_escritura_pendiente(pagina):
    pagina.goto(SITIO + "/admin.html")
    pagina.evaluate("""() => {
        tokenAdmin = 'sesion-original';
        const negocios = ['Norte', 'Sur'].map((nombre, i) => ({
            id: i+1, slug: nombre.toLowerCase(), nombre, email: nombre+'@example.org',
            activo: true, invitacion_pendiente: true, nivel: 'solo'
        }));
        api = async (ruta, metodo = 'GET') => {
            if (ruta.startsWith('/admin/negocios?')) return {
                negocios: structuredClone(negocios), pagina: 1, paginas: 1, total: 2, clics: {}, giros: []
            };
            if (metodo === 'GET') return [];
            if (ruta.endsWith('/cotizar-cobro')) return {importe: 199, oferta_version: '1'};
            return new Promise((ok, fallo) => {
                window.entregar = resultado => {
                    delete window.entregar;
                    if (resultado.error) fallo(Error(resultado.error));
                    else ok(resultado);
                };
            });
        };
        return cargarNegocios();
    }""")


def test_invitacion_tras_refrescar_lista(pagina):
    _admin_con_escritura_pendiente(pagina)
    renovar = pagina.locator('[data-admin-action="renovar-invitacion"][data-id="1"]')
    for salir in (False, True):
        renovar.click()
        pagina.get_by_role("button", name="Crear invitación").click()
        pagina.wait_for_function("!!window.entregar")
        pagina.evaluate("cargarNegocios()")
        if salir:
            pagina.evaluate("cerrarSesion(false)")
        else:
            pagina.evaluate("abrirVence(2)")
        pagina.evaluate("entregar({invitacion: 'invitacion-nueva'})")
        if not salir:
            texto = pagina.locator("#listo-texto")
            expect(texto).to_be_visible()
            assert "Norte" in texto.input_value() and "#invitacion=invitacion-nueva" in texto.input_value()
            pagina.locator('[data-admin-click="cerrar-listo"]').click()
            expect(pagina.locator("#modal-vence .vence-nombre")).to_have_text("Sur")
            pagina.keyboard.press("Escape")
        expect(pagina.locator("#modal-listo")).to_be_hidden()
        expect(pagina.locator("#listo-texto")).to_have_value("")


def test_activo_y_cortesia_con_otro_editor(pagina):
    _admin_con_escritura_pendiente(pagina)
    campo = pagina.locator
    for fallo in (False, True):
        campo('[data-admin-action="cambiar-activo"][data-id="1"]').click()
        campo("dialog.decision .decision-accion").click()
        pagina.wait_for_function("!!window.entregar")
        pagina.evaluate("cargarNegocios()")
        pagina.evaluate("abrirVence(2)")
        lectura = pagina.evaluate("lecturaLista")
        pagina.evaluate("r => entregar(r)", {"error": "Error de estado"} if fallo else {"mensaje": "Desactivado"})
        expect(campo("#toast")).to_contain_text("Error de estado" if fallo else "Desactivado")
        assert pagina.evaluate("lecturaLista") == lectura + int(not fallo)
        expect(campo(".vence-nombre")).to_have_text("Sur")
        pagina.keyboard.press("Escape")

    for destino in ("original", "otro", "error"):
        pagina.evaluate("abrirVence(1)")
        campo("#vence-fecha").fill("2031-01-01")
        campo('[data-admin-click="guardar-vencimiento"]').click()
        campo("dialog.decision .decision-accion").click()
        pagina.wait_for_function("!!window.entregar")
        if destino != "original":
            pagina.keyboard.press("Escape")
            pagina.evaluate("abrirVence(2)")
        campo("#vence-fecha").fill("2032-01-01")
        lectura = pagina.evaluate("lecturaLista")
        pagina.evaluate("r => entregar(r)", {"error": "Sin cortesía"} if destino == "error" else {"mensaje": destino})
        expect(campo("#toast")).to_contain_text("Sin cortesía" if destino == "error" else destino)
        assert pagina.evaluate("lecturaLista") == lectura + int(destino != "error")
        if destino == "original":
            expect(campo("#modal-vence")).to_be_hidden()
        else:
            expect(campo(".vence-nombre")).to_have_text("Sur")
            expect(campo("#vence-fecha")).to_have_value("2032-01-01")
            expect(campo("#cobro-msg")).to_be_empty()
            pagina.keyboard.press("Escape")


def test_cobro_tardio_no_modifica_otro_negocio(pagina):
    _admin_con_escritura_pendiente(pagina)
    campo = pagina.locator
    for fallo in (False, True):
        pagina.evaluate("abrirVence(1)")
        campo("#cobro-ref").fill("PAGO-1")
        campo("#cobro-metodo").select_option("mercado_pago")
        campo("#cobro-aceptacion").fill("ACEPTA-1")
        campo("#cobro-importe").fill("199")
        campo('[data-admin-click="registrar-cobro"]').click()
        campo("dialog.decision .decision-accion").click()
        pagina.wait_for_function("!!window.entregar")
        pagina.keyboard.press("Escape")
        pagina.evaluate("abrirVence(2)")
        campo("#cobro-ref").fill("PAGO-2")
        lectura = pagina.evaluate("lecturaLista")
        pagina.evaluate("r => entregar(r)", {"error": "Falló el pago"} if fallo else
                        {"recibo": 17, "importe": 199, "hasta": "2031-01-01"})
        expect(campo("#toast")).to_contain_text("Norte · " + ("Falló el pago" if fallo else "Recibo #17"))
        assert pagina.evaluate("lecturaLista") == lectura + int(not fallo)
        expect(campo("#cobro-msg")).to_be_empty()
        expect(campo("#cobro-ref")).to_have_value("PAGO-2")
        pagina.keyboard.press("Escape")


def test_cancelacion_publica_tras_cambiar_vista(pagina, negocio, client, fecha_futura):
    from test_bloque5 import reserva
    slug = negocio["slug"]
    token = client.post(f"/publico/{slug}/agendar", json=reserva(negocio, fecha_futura)).json()["token"]
    pagina.goto(SITIO + f"/cita.html?n={slug}#t={token}")
    pagina.get_by_role("button", name="Cancelar mi cita").click()
    pagina.evaluate("""() => {
        const enviar = apiPublica;
        apiPublica = async (...args) => {
            const r = await enviar(...args);
            if (args[0].endsWith('/cancelar')) await new Promise(ok => window.entregar = ok);
            return r;
        };
    }""")
    pagina.locator("dialog.decision .decision-accion").click()
    pagina.wait_for_function("!!window.entregar")
    pagina.evaluate("mostrarVista('vista-mis-citas'); entregar()")
    expect(pagina.locator("#mis-citas-lista")).to_contain_text("No tienes citas")
    assert not pagina.evaluate("_leerCitas(_slug)")
    expect(pagina.locator("#cita-estado")).to_have_text("Cita cancelada")


def test_catalogo_no_cierra_otro_formulario(pagina, dueno, negocio):
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#pantalla-agenda")).to_be_visible()
    pagina.evaluate("""() => {
        escribirPanel = () => new Promise(ok => window.entregar = () => ok({}));
    }""")
    for tipo, prefijo, aviso in [("Servicio", "srv", "Servicio creado"), ("Variante", "var", "Variante creada"),
                                  ("Extra", "ext", "Extra creado"), ("Prestador", "prest", "Listo")]:
        abrir = "abrirForm" + tipo + ("(1)" if tipo in ("Variante", "Extra") else "()")
        pagina.evaluate(abrir)
        nombre = pagina.locator(f"#{prefijo}-nombre")
        nombre.fill("Primero")
        if tipo != "Prestador":
            pagina.locator(f"#{prefijo}-precio").fill("100")
        pagina.locator("#btn-guardar-" + tipo.lower()).click()
        pagina.keyboard.press("Escape")
        pagina.evaluate(abrir)
        nombre.fill("Segundo")
        pagina.evaluate("entregar()")
        expect(pagina.locator("#toast")).to_contain_text(aviso)
        expect(nombre).to_be_visible()
        expect(nombre).to_have_value("Segundo")
        pagina.keyboard.press("Escape")


def test_catalogo_admin_avisa_sin_limpiar_otro_negocio(pagina):
    _admin_con_escritura_pendiente(pagina)
    pagina.evaluate("""() => {
        cargarCatalogo = async () => {};
        return abrirCatalogo(1);
    }""")
    for tipo in ("servicio", "prestador"):
        pagina.evaluate("verSeccionCat('" + ("equipo" if tipo == "prestador" else "servicios") + "')")
        pagina.evaluate("guardar" + tipo.capitalize() + "({preventDefault() {}}); void 0")
        pagina.wait_for_function("!!window.entregar")
        pagina.keyboard.press("Escape")
        pagina.evaluate("abrirCatalogo(2)")
        campo = pagina.locator("#srv-nombre")
        campo.fill("Segundo negocio")
        pagina.evaluate("mensaje => entregar({mensaje})", tipo + " guardado")
        expect(pagina.locator("#toast")).to_have_text(tipo + " guardado")
        expect(campo).to_have_value("Segundo negocio")
        pagina.keyboard.press("Escape")
        pagina.evaluate("abrirCatalogo(1)")


def test_confirmaciones_de_acceso_tras_cerrar_editor(pagina, dueno):
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#pantalla-agenda")).to_be_visible()
    pagina.evaluate("""() => {
        abrirCambiarPassword();
        api = () => new Promise(ok => window.entregar = () => ok({}));
    }""")
    pagina.locator("#pwd-actual").fill("anterior")
    for control in ("#pwd-nueva", "#pwd-repetir"):
        pagina.locator(control).fill("nueva-local-123")
    pagina.locator("#btn-guardar-pwd").click()
    pagina.keyboard.press("Escape")
    pagina.evaluate("abrirCambiarPassword(); entregar()")
    expect(pagina.locator("#toast")).to_have_text("Contraseña actualizada")
    expect(pagina.locator("#modal-pwd")).to_be_visible()

    _admin_con_escritura_pendiente(pagina)
    pagina.evaluate("""() => {
        abrirModal("modal-factor");
        altaFactor = "prueba";
        guardarFactor({preventDefault() {}});
    }""")
    pagina.keyboard.press("Escape")
    pagina.evaluate("entregar({mensaje:'Sesiones cerradas'})")
    expect(pagina.locator("#pantalla-login")).to_be_visible()
    expect(pagina.locator("#login-msg")).to_have_text("Sesiones cerradas")


def test_reintentar_recarga_panel_si_falta_un_script(pagina, dueno):
    from navegador import cabeceras_csp
    _sesion(pagina, "citas_token", dueno)
    token = pagina.evaluate("localStorage.citas_token")
    pagina.route("**/panel.html", lambda r: r.fulfill(path=WEB / "panel.html", headers=cabeceras_csp()))
    for archivo in ("auth", "panel-eventos", "agenda"):
        pagina.route(f"**/js/{archivo}.js*", lambda r: r.abort(), times=1)
        pagina.goto(SITIO + "/panel.html")
        expect(pagina.locator("#pantalla-error")).to_be_visible()
        expect(pagina.locator("#pantalla-arranque:visible, #pantalla-login:visible")).to_have_count(0)
        with pagina.expect_navigation():
            pagina.locator("#pantalla-error").get_by_role("button", name="Reintentar").click()
        assert pagina.evaluate("performance.getEntriesByType('navigation')[0].type") == "reload"
        expect(pagina.locator("#pantalla-agenda")).to_be_visible()
        assert pagina.evaluate("localStorage.citas_token") == token


def test_script_bloqueado_no_deja_el_logo_indefinidamente(pagina, dueno):
    _sesion(pagina, "citas_token", dueno)
    pagina.clock.install()
    pendientes = []
    pagina.route("**/js/auth.js*", lambda r: pendientes.append(r), times=1)
    pagina.goto(SITIO + "/panel.html", wait_until="commit")
    pagina.wait_for_function("document.querySelector('script[src*=respaldo]') && document.querySelector('#barra')")
    pagina.clock.fast_forward(20_100)
    expect(pagina.locator("#pantalla-error")).to_be_visible()
    pendientes[0].fulfill(path=WEB / "js" / "auth.js")
    pagina.wait_for_load_state()
    expect(pagina.locator("#pantalla-error")).to_be_visible()
    expect(pagina.locator("#pantalla-arranque")).to_be_hidden()


def test_reabrir_panel_restaura_una_pantalla_valida(pagina, dueno):
    _sesion(pagina, "citas_token", dueno)
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#pantalla-agenda")).to_be_visible()
    pagina.evaluate("irA('recordatorios')")
    expect(pagina.locator("#pantalla-recordatorios")).to_be_visible()
    pagina.goto(SITIO + "/privacidad.html")
    pagina.goto(SITIO + "/panel.html")
    assert pagina.evaluate("performance.getEntriesByType('navigation')[0].type") == "navigate"
    expect(pagina.locator("#pantalla-recordatorios")).to_be_visible()
    pagina.goto(SITIO + "/privacidad.html")
    pagina.evaluate("localStorage.setItem('citas_pantalla', 'login')")
    pagina.goto(SITIO + "/panel.html")
    expect(pagina.locator("#pantalla-agenda")).to_be_visible()
    expect(pagina.locator("#pantalla-login")).to_be_hidden()


def test_logo_arranque_aislado_por_negocio(pagina, dueno, negocio):
    _sesion(pagina, "citas_token", dueno)
    logo = f"/publico/{negocio['slug']}/imagen/logo?v=prueba"
    clave = f"citas_ficha:{dueno['id_usuario']}"
    ficha = {"nombre_negocio": "Estudio Norte", "slug": negocio["slug"], "logo_url": logo}
    for caso in ("propio", "otra_cuenta", "sin_imagen"):
        ficha["id_negocio"] = negocio["id"] + int(caso == "otra_cuenta")
        pagina.evaluate("([clave, datos]) => localStorage.setItem(clave, JSON.stringify(datos))", [clave, ficha])
        pendientes = []

        def demorar(route):
            if route.request.method == "GET":
                pendientes.append(route)
            else:
                route.fallback()

        def imagen(route):
            if caso == "sin_imagen":
                return route.abort()
            return route.fulfill(path=WEB / "icons" / "icon-192-v2.png")

        pagina.route("**/yo", demorar)
        pagina.route(f"http://{API}{logo}", imagen)
        with pagina.expect_request(lambda r: r.method == "GET" and urlsplit(r.url).path == "/yo"):
            pagina.goto(SITIO + "/panel.html")
        icono = pagina.locator("#logo-arranque")
        expect(icono).to_be_visible()
        expect(icono).to_have_attribute("src", f"http://{API}{logo}" if caso == "propio" else "icons/icon-192-v2.png")
        assert icono.evaluate("el => el.naturalWidth > 0")
        pagina.wait_for_function("typeof iniciarPanel === 'function'")
        pendientes[0].fallback()
        expect(pagina.locator("#pantalla-agenda")).to_be_visible()
        pagina.unroute("**/yo", demorar)
        pagina.unroute(f"http://{API}{logo}", imagen)


def test_arranque_espera_solo_el_contenido_inicial(pagina, dueno, negocio):
    _sesion(pagina, "citas_token", dueno)
    pagina.add_init_script("""(() => {
        const enviar = window.fetch;
        window.fetch = async (url, ...args) => {
            if (new URL(url, location.href).pathname === localStorage.pausar) {
                await new Promise(ok => { window.continuarArranque = ok; });
            }
            return enviar.call(window, url, ...args);
        };
    })()""")
    arranque = pagina.locator("#pantalla-arranque")
    for nombre, ruta in [
        ("agenda", "agenda"), ("resumen", "resumen"), ("recordatorios", "recordatorios"),
        ("servicios", "servicios/extras"), ("prestadores", "prestadores"),
        ("horarios", f"prestadores/{negocio['luis']}/horarios"), ("bloqueos", "bloqueos"),
        ("telefonos", "telefonos_bloqueados"), ("apariencia", "apariencia"),
        ("agenda", "servicios"),  # El filtro es secundario, no debe retener las citas.
    ]:
        pagina.evaluate("([p, r]) => { localStorage.citas_pantalla = p; localStorage.pausar = '/panel/' + r; }",
                        [nombre, ruta])
        pagina.goto(SITIO + "/panel.html")
        pagina.wait_for_function("!!window.continuarArranque")
        pantalla = pagina.locator("#pantalla-" + nombre)
        if ruta == "servicios":
            expect(pantalla).to_be_visible()
        else:
            expect(arranque).to_be_visible()
            expect(pantalla).to_be_hidden()
        expect(pagina.locator("#pantalla-login")).to_be_hidden()
        pagina.evaluate("continuarArranque()")
        expect(pantalla).to_be_visible()
        expect(arranque).to_be_hidden()
        contenido = pagina.locator("#agenda-lista") if nombre == "agenda" else pantalla
        assert "Cargando" not in contenido.inner_text()
        assert "Reintentar" not in contenido.inner_text()


def test_arranque_reintenta_apartado_sin_perder_sesion(pagina, dueno):
    _sesion(pagina, "citas_token", dueno)
    pagina.evaluate("localStorage.citas_pantalla = 'apariencia'")
    pagina.route("**/panel/apariencia", lambda r: r.abort(), times=1)
    pagina.goto(SITIO + "/panel.html")
    error = pagina.locator("#pantalla-error")
    expect(error).to_be_visible()
    expect(pagina.locator("#pantalla-arranque")).to_be_hidden()
    assert pagina.evaluate("localStorage.citas_token") == dueno["headers"]["Authorization"].split()[1]
    error.get_by_role("button", name="Reintentar").click()
    expect(pagina.locator("#pantalla-apariencia")).to_be_visible()
    expect(error).to_be_hidden()
