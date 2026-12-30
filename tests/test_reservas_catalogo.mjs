import { webcrypto } from "node:crypto";
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function diferida() {
    let resolver;
    const promesa = new Promise(resolve => { resolver = resolve; });
    return { promesa, resolver };
}

function interfaz(nombres) {
    const nodos = {};
    const controles = new Map();
    const elemento = id => nodos[id] ??= {
        value: "", innerHTML: "", textContent: "", disabled: false,
        addEventListener() {}, classList: { toggle() {} },
        querySelectorAll: () => controles.get(id) ?? [],
    };
    const listeners = {};
    const contexto = vm.createContext({
        crypto: webcrypto, URLSearchParams, API_URL: "http://127.0.0.1:8000", Element: class {},
        window: { location: { hostname: "localhost" }, addEventListener() {} },
        document: { getElementById: elemento, querySelectorAll: () => [],
            addEventListener: (tipo, fn) => { listeners[tipo] = fn; } },
        esc: s => String(s).replaceAll("<", "&lt;"), dinero: v => "$" + v,
        capturarContextoModal: () => ({ mismaSesion: () => true, mismaVentana: () => true }),
        abrirModal() {}, cerrarModal() {}, mostrarToast() {}, cargarAgenda() {},
        _hora12Cita: h => h, sesionCachePanel: {}, hoyMX: () => "2030-02-03",
    });
    Object.assign(contexto, {AbortController, setTimeout, clearTimeout});
    for (const nombre of ["peticion", ...nombres]) {
        vm.runInContext(readFileSync(`web/js/${nombre}.js`, "utf8"), contexto);
    }
    return { contexto, elemento, controles, listeners, correr: codigo => vm.runInContext(codigo, contexto) };
}

test("panel: el mismo paquete cotizado se usa para horarios y para reservar", async () => {
    const { contexto, elemento, controles, correr } = interfaz(["agendar"]);
    correr(`_srvCita = [{id: 2, padre_id: 1, precio: 100, duracion_min: 30}];
        _extrasCita = [
            {id: 8, servicio_id: 1, nombre: "<Extra>", precio: 25, duracion_min: 15},
            {id: 9, servicio_id: 5, nombre: "Extra ajeno", precio: 30, duracion_min: 5}
        ];`);
    for (const [id, valor] of Object.entries({
        "cit-servicio": "2", "cit-prestador": "4", "cit-fecha": "2030-02-03", "cit-nombre": "Ana López",
    })) elemento(id).value = valor;
    correr("_pintarExtrasCita()");
    assert.match(elemento("cit-extras-lista").innerHTML, /&lt;Extra>/);
    assert.doesNotMatch(elemento("cit-extras-lista").innerHTML, /Extra ajeno/);
    controles.set("cit-extras-lista", [{value: "8"}]);
    const llamadas = [];
    contexto.api = async (ruta, metodo, datos) => {
        llamadas.push({ruta, metodo, datos});
        if (ruta === "/panel/cotizar" && !datos.extras_ids.length) {
            return { cotizacion_token: "sin-extras", precio: 100, duracion_min: 30 };
        }
        if (ruta === "/panel/cotizar") return { cotizacion_token: "cotizacion-A", precio: 125, duracion_min: 45 };
        if (ruta.startsWith("/panel/horas_libres")) return { horas: ["10:00"] };
        return { id: 1 };
    };
    await contexto.cargarHorasCita();
    assert.deepEqual([...llamadas[0].datos.extras_ids], [8]);
    assert.match(llamadas[1].ruta, /cotizacion=cotizacion-A/);
    assert.equal(elemento("cit-total").textContent, "$125 · 45 min");
    elemento("cit-hora").value = "10:00";
    await contexto.guardarCita();
    assert.equal(llamadas[2].datos.cotizacion_token, "cotizacion-A");
    controles.set("cit-extras-lista", []);
    await contexto.cargarHorasCita();
    assert.equal(llamadas[3].ruta, "/panel/cotizar");
    assert.deepEqual([...llamadas[3].datos.extras_ids], []);
    assert.match(llamadas[4].ruta, /cotizacion=sin-extras/);
    assert.doesNotMatch(llamadas[4].ruta, /cotizacion-A/);
    assert.equal(correr("_cotizacionCita"), "sin-extras");
    assert.equal(elemento("cit-total").textContent, "$100 · 30 min");
    assert.equal(elemento("cit-hora").value, "");
});

test("panel: una cotización tardía se descarta al cambiar los extras", async () => {
    const { contexto, elemento, controles, correr } = interfaz(["agendar"]);
    correr("_srvCita = [{id: 2, padre_id: 1, precio: 100, duracion_min: 30}];");
    elemento("cit-servicio").value = "2";
    elemento("cit-prestador").value = "4";
    elemento("cit-fecha").value = "2030-02-03";
    controles.set("cit-extras-lista", [{value: "8"}]);
    const vieja = diferida();
    const rutas = [];
    contexto.api = (ruta, metodo, datos) => {
        rutas.push(ruta);
        if (ruta === "/panel/cotizar" && !datos.extras_ids.length) {
            return Promise.resolve({ cotizacion_token: "vigente", precio: 100, duracion_min: 30 });
        }
        return ruta === "/panel/cotizar" ? vieja.promesa : Promise.resolve({ horas: ["10:00"] });
    };
    const anterior = contexto.cargarHorasCita();
    controles.set("cit-extras-lista", []);
    const actual = contexto.cargarHorasCita();
    assert.equal(correr("_cotizacionCita"), null);
    await actual;
    vieja.resolver({ cotizacion_token: "obsoleta", precio: 150, duracion_min: 60 });
    await anterior;
    assert.equal(rutas.length, 3);
    assert.match(rutas[2], /cotizacion=vigente/);
    assert.equal(correr("_cotizacionCita"), "vigente");
    assert.equal(elemento("cit-total").textContent, "$100 · 30 min");
});

test("público: prevalece la última cotización y agendar otra vuelve al catálogo", async () => {
    const { contexto, correr, elemento } = interfaz(["hora", "cita", "cita-confirmar"]);
    const anterior = diferida();
    const reciente = diferida();
    contexto.pedirCotizacion = (_ruta, _metodo, datos) => datos.prestador_id === 4 ? anterior.promesa : reciente.promesa;
    correr(`apiPublica = pedirCotizacion; _marcar = () => {}; _ocultarPasos = () => {};
        _revelar = () => {}; _pintarDias = () => {}; mostrarVista = () => {};
        _slug = "salon";
        _negocio = { servicios: [{ id: 1, nombre: "Corte", precio: 100, duracion_min: 30 }] };
        _sel.servicio = 1; _sel.servicioRaiz = 1; _sel.extrasIds = [8];`);
    const uno = contexto.elegirPrestador(4, {});
    const dos = contexto.elegirPrestador(5, {});
    reciente.resolver({ cotizacion_token: "nueva", precio: 125, duracion_min: 45 });
    await dos;
    anterior.resolver({ cotizacion_token: "vieja", precio: 200, duracion_min: 90 });
    await uno;
    assert.equal(correr("_sel.cotizacionToken"), "nueva");
    assert.equal(correr("_sel.duracionTotal"), 45);
    contexto.agendarOtra();
    assert.equal(correr("_sel.cotizacionToken"), null);
    assert.equal(correr("_sel.extrasIds.length"), 0);
    assert.match(elemento("lista-servicios").innerHTML, /data-accion="elegir-servicio"/);
});

test("el precio desde excluye variantes inactivas y cae al precio base", () => {
    const { contexto, correr } = interfaz(["servicios"]);
    correr(`_servicios = [{ id: 1, nombre: "Corte", precio: 100, activo: true, duracion_min: 30 },
        { id: 2, padre_id: 1, nombre: "Corta", precio: 20, activo: false, duracion_min: 30 },
        { id: 3, padre_id: 1, nombre: "Larga", precio: 150, activo: true, duracion_min: 45 }];`);
    assert.match(contexto._htmlServicios(), /Desde \$150/);
    correr("_servicios[2].activo = false");
    assert.doesNotMatch(contexto._htmlServicios(), /Desde/);
    assert.match(contexto._htmlServicios(), /\$100/);
});

for (const panel of [false, true]) {
    test(`A01: ${panel ? "panel" : "público"} vuelve a pedir confirmación sin extras`, async () => {
        const { contexto, correr, elemento } = interfaz(panel ? ["agendar"] : ["hora", "cita", "cita-confirmar"]);
        const envios = [];
        let version = 0;
        contexto.api = async (ruta, metodo, datos) => {
            if (ruta.endsWith("/cotizar")) {
                assert.deepEqual([...datos.extras_ids], []);
                return ++version === 1 ? { cotizacion_token: "antes", precio: 150, duracion_min: 30 }
                    : { cotizacion_token: "despues", precio: 240, duracion_min: 45 };
            }
            if (ruta.includes("horas_libres")) return { horas: ["10:00"] };
            envios.push(datos.cotizacion_token);
            if (envios.length === 1) throw Object.assign(new Error("El precio o la duración cambió. Vuelve a cotizar."), {status: 422});
            return {token: "comprobante"};
        };
        if (panel) {
            elemento("cit-servicio").value = "1";
            elemento("cit-prestador").value = "4";
            elemento("cit-fecha").value = "2030-02-03";
            elemento("cit-nombre").value = "Ana";
            await contexto.cargarHorasCita();
        } else {
            correr(`apiPublica = api; _marcar = _ocultarPasos = _revelar = _pintarDias = mostrarListo = () => {};
                _slug = "salon"; _negocio = { servicios: [{ id: 1, nombre: "Corte", precio: 150, duracion_min: 30 }],
                    prestadores: [{id: 4, nombre: "Ana"}] };
                _sel.servicio = _sel.servicioRaiz = 1;`);
            elemento("lista-prestadores").querySelector = () => ({});
            elemento("cli-nombre").value = "Ana";
            elemento("cli-telefono").value = "2281112233";
            elemento("cli-nombre").removeAttribute = elemento("cli-telefono").removeAttribute = () => {};
            await contexto.elegirPrestador(4, {});
        }
        const enviar = panel ? contexto.guardarCita : contexto.confirmar;
        function elegir() {
            if (panel) elemento("cit-hora").value = "10:00";
            else correr('_sel.fecha = "2030-02-03"; elegirHora("10:00", {})');
        }
        elegir();
        await enviar();
        assert.deepEqual(envios, ["antes"]);
        assert.ok(panel ? !elemento("cit-hora").value : !correr("_sel.hora"));
        assert.match(elemento(panel ? "cit-msg" : "estado-cotizacion").textContent, /240.*45 min/);
        elegir();
        assert.match(panel ? elemento("cit-total").textContent : elemento("resumen").innerHTML, /240/);
        await enviar();
        assert.deepEqual(envios, ["antes", "despues"]);
    });
}

test("B03: causas de reserva y espera solo cuando la indica el servidor", async () => {
    const { contexto } = interfaz(["cita", "cita-confirmar"]);
    const clasificar = contexto._mensajeErrorReserva;
    assert.match(clasificar(new Error("Ese servicio no está disponible con ese prestador")), /otro servicio/i);
    const telefono = clasificar(new Error("No se pudo agendar con este número. Comunícate con el negocio por WhatsApp."));
    assert.match(telefono, /negocio/i);
    assert.doesNotMatch(telefono, /bloquead|otra hora/i);
    for (const [status, codigo, espera, patron] of [
        [404, "SERVICIO_NO_DISPONIBLE", null, /otro servicio/i],
        [403, "CONTACTAR_NEGOCIO", null, /comunícate/i],
        [409, "HORA_OCUPADA", null, /otra hora/i],
        [409, "LIMITE_CITAS", null, /Mis citas/],
        [429, "LIMITE_DIARIO", null, /diario/i],
        [429, null, null, /intentos/i],
        [429, null, "45", /45 segundos/],
    ]) {
        const headers = new Headers();
        if (codigo) headers.set("X-Codigo-Reserva", codigo);
        if (espera) headers.set("Retry-After", espera);
        contexto.fetch = async () => ({ok: false, status, headers, json: async () => ({detail: "Mensaje actualizado"})});
        await assert.rejects(contexto.apiPublica("/publico/salon/agendar", "POST", {}), error => {
            const texto = clasificar(error);
            assert.match(texto, patron);
            assert.doesNotMatch(texto, /bloquead/i);
            if (!espera) assert.doesNotMatch(texto, /minuto|segundo/i);
            return true;
        });
    }
});

test("A01: al guardar A, una respuesta tardía no cierra B ni prepara su aviso", async () => {
    for (const cambio of ["otra", "misma", "sesion", "error", "ninguno"]) {
        const { contexto, elemento } = interfaz(["auth", "agendar", "avisar-cliente"]);
        const guardado = diferida();
        const abiertas = new Set();
        for (const id of ["modal-cita", "modal-avisar"]) {
            elemento(id).classList = { add: () => abiertas.add(id), remove: () => abiertas.delete(id) };
            elemento(id).querySelector = () => null;
        }
        const citas = [1, 2].map(id => ({ id, cliente_nombre: "Cliente " + id,
            cliente_telefono: "228111222" + id, hora_inicio: "10:00", fecha: "2030-02-03",
            prestador_id: 1, servicio_id: 1, servicio: "Corte" }));
        Object.assign(contexto, {
            _citasAgenda: citas, contextoDialogo: () => () => true, pedirDecision: async () => true, hoyMX: () => "2030-02-03", htmlTiraDias: () => "",
            sesionCachePanel: {token: "uno"}, cachePanelVigente: s => s === contexto.sesionCachePanel,
            mostrarToast() {}, hora12: String, fichaPanel: () => null,
            api: async ruta => {
                if (ruta.includes("horas_libres")) return {horas: ["11:00"]};
                if (ruta === "/yo") return {};
                assert.equal(ruta, "/panel/citas/1/reprogramar");
                await guardado.promesa;
                if (cambio === "error") throw new Error("Falló A");
            },
        });
        contexto.abrirMoverCita(1);
        elemento("cit-hora").value = "11:00";
        const respuesta = contexto.guardarCita();
        await Promise.resolve();  // ya se confirmó y la escritura está en curso
        if (cambio === "sesion") contexto.sesionCachePanel = {token: "dos"};
        else if (cambio !== "ninguno") {
            contexto.cerrarModal("modal-cita");
            contexto.abrirMoverCita(cambio === "misma" ? 1 : 2);
        }
        guardado.resolver();
        await respuesta;
        assert.equal(elemento("cit-msg").textContent, "");
        if (cambio === "ninguno") {
            assert.match(elemento("avi-enlace").href, /^https:\/\/wa.me\/522281112221\?/);
            assert.ok(abiertas.has("modal-avisar"));
        } else {
            assert.ok(abiertas.has("modal-cita"), cambio);
            assert.equal(elemento("avi-enlace").href, undefined);
            assert.equal(elemento("agenda-fecha").value, "");
        }
    }
});

test("A01: el resultado y el refresco dependen de la sesión, no de la ventana", async () => {
    for (const accion of ["nueva", "mover", "cancelar"]) {
        for (const falla of [false, true]) {
            for (const cambiaSesion of [false, true]) {
                const { contexto, elemento, correr } = interfaz(["auth", "agendar"]);
                const espera = diferida();
                const mensajes = [];
                let recargas = 0;
                Object.assign(contexto, {
                    navigator: {}, setInterval() {}, setTimeout() {},
                    sesionCachePanel: { token: "uno" }, cachePanelVigente: s => s === contexto.sesionCachePanel,
                    api: async () => {
                        await espera.promesa;
                        if (falla) throw new Error("Error de prueba");
                    },
                    ofrecerAvisoCliente: () => assert.fail("No debe ofrecer WhatsApp"),
                    mostrarToast: (texto, error = false) => mensajes.push({ texto, error }),
                });
                correr(readFileSync("web/js/agenda.js", "utf8"));
                contexto.cargarAgenda = () => recargas++;
                correr('_citasAgenda = [{ id: 1, cliente_nombre: "Ana", hora_inicio: "09:00" }]');
                if (accion === "mover") correr("_citaMover = _citasAgenda[0]");
                elemento("cit-nombre").value = "Ana";
                elemento("cit-hora").value = "11:00";
                elemento("cit-fecha").value = "2030-02-03";
                const pendiente = accion === "cancelar" ? contexto.cambiarEstadoCita(1, "cancelada")
                    : contexto.guardarCita();
                elemento("modal-cita").classList.add = () => {};
                elemento("modal-cita").querySelector = () => null;
                contexto.abrirModal("modal-cita");
                elemento("cit-nombre").value = "Bea";
                elemento("cit-msg").textContent = "Formulario de Bea";
                elemento("agenda-fecha").value = "2030-02-06";
                if (cambiaSesion) contexto.sesionCachePanel = { token: "dos" };
                espera.resolver();
                await pendiente;
                assert.equal(recargas, cambiaSesion ? 0 : 1, accion);
                assert.equal(mensajes.length, cambiaSesion ? 0 : 1);
                if (!cambiaSesion) {
                    assert.equal(mensajes[0].error, falla);
                    assert.match(mensajes[0].texto, /Ana/);
                    assert.doesNotMatch(mensajes[0].texto, /Bea/);
                    assert.match(mensajes[0].texto, falla ? /Error de prueba/ : /agendada|movida|cancelada/);
                }
                assert.equal(elemento("cit-msg").textContent, "Formulario de Bea");
                assert.equal(elemento("agenda-fecha").value, "2030-02-06");
            }
        }
    }
});

test("A11: con respuesta incierta solo consulta, incluso al volver a pulsar", async () => {
    const { contexto, correr, elemento } = interfaz(["cita", "cita-confirmar"]);
    correr('_slug = "salon"; _sel.hora = "10:00"');
    elemento("cli-nombre").value = "Ana";
    elemento("cli-telefono").value = "2281112233";
    elemento("cli-nombre").removeAttribute = elemento("cli-telefono").removeAttribute = () => {};
    const solicitudes = [];
    let recuperada;
    contexto.mostrarListo = cita => { recuperada = cita.token; };
    contexto.apiPublica = async (ruta, metodo, datos) => {
        solicitudes.push([ruta, datos.intento_id]);
        if (solicitudes.length <= 2) throw new Error("Sin conexión");
        return {token: "enlace"};
    };
    await contexto.confirmar();
    assert.match(elemento("msg-error").textContent, /contacta al negocio/);
    await contexto.confirmar();
    const id = solicitudes[0][1];
    assert.match(id, /^[a-f0-9]{64}$/);
    assert.deepEqual(solicitudes, [["/publico/salon/agendar", id],
        ["/publico/salon/consultar-intento", id], ["/publico/salon/consultar-intento", id]]);
    assert.equal(recuperada, "enlace");
    assert.equal(correr("_pendiente()"), null);
});

function reservaA11() {
    const ui = interfaz(["cita", "cita-confirmar"]);
    const { contexto, correr, elemento } = ui;
    const guardado = new Map();
    contexto.sessionStorage = {
        getItem: clave => guardado.get(clave) ?? null,
        setItem: (clave, valor) => guardado.set(clave, valor),
        removeItem: clave => guardado.delete(clave),
    };
    correr(`_slug = "salon"; Object.assign(_sel, {servicio: 7, prestador: 2,
        fecha: "2030-02-03", hora: "10:00", cotizacionToken: "original"})`);
    elemento("cli-nombre").value = "Ana";
    elemento("cli-telefono").value = "2281112233";
    elemento("cli-nombre").removeAttribute = elemento("cli-telefono").removeAttribute = () => {};
    contexto.mostrarListo = cita => { ui.comprobante = cita.token; };
    return ui;
}

test("A11: petición que nunca llegó y doble toque conservan un solo intento", async () => {
    const { contexto, correr } = reservaA11();
    const envios = [];
    const consulta = diferida();
    contexto.apiPublica = async (ruta, metodo, datos) => {
        if (ruta.endsWith("/consultar-intento")) {
            await consulta.promesa;
            throw Object.assign(new Error("Sin registro"), {status: 404});
        }
        envios.push(structuredClone(datos));
        if (envios.length === 1) throw new Error("Sin conexión");
        return {token: "confirmada"};
    };
    const primero = contexto.confirmar();
    const segundo = contexto.confirmar();
    correr('_sel.hora = "15:00"; _sel.cotizacionToken = "otra"');
    consulta.resolver();
    await Promise.all([primero, segundo]);
    assert.equal(envios.length, 2);
    assert.match(envios[0].intento_id, /^[a-f0-9]{64}$/);
    assert.deepEqual(envios[0], envios[1]);
    assert.equal(correr("_pendiente()"), null);
    assert.equal(contexto.sessionStorage.getItem("reserva:salon"), null);
});

for (const vencida of [false, true]) {
    test(`A11: libera el intento si al reenviar ${vencida ? "venció la cotización" : "se ocupó la hora"}`, async () => {
        const { contexto, correr } = reservaA11();
        const pasos = [];
        let envios = 0;
        contexto.renovarCotizacionPublica = () => pasos.push("cotizar");
        contexto._horaOcupada = () => pasos.push("hora");
        contexto.apiPublica = async ruta => {
            if (ruta.endsWith("/consultar-intento")) throw Object.assign(new Error(), {status: 404});
            if (++envios === 1) throw new Error("Sin conexión");
            if (vencida) throw Object.assign(new Error("La cotización no es válida o ya venció"), {status: 422});
            throw Object.assign(new Error("Hora ocupada"), {status: 409, codigo: "HORA_OCUPADA"});
        };
        await contexto.confirmar();
        assert.deepEqual(pasos, [vencida ? "cotizar" : "hora"]);
        assert.equal(correr("_pendiente()"), null);
        assert.equal(contexto.sessionStorage.getItem("reserva:salon"), null);
    });
}

test("A11: el reenvío fallido espera al usuario y consulta antes de volver a enviar", async () => {
    const ui = reservaA11();
    const llamadas = [];
    ui.contexto.apiPublica = async ruta => {
        llamadas.push(ruta.split("/").pop());
        if (llamadas.length === 2) throw Object.assign(new Error(), {status: 404});
        if (llamadas.length === 4) return {token: "guardada"};
        throw Object.assign(new Error(), {status: 503});
    };
    await ui.contexto.confirmar();
    assert.deepEqual(llamadas, ["agendar", "consultar-intento", "agendar"]);
    assert.ok(ui.correr("_pendiente()"));
    await ui.contexto.confirmar();
    assert.equal(ui.comprobante, "guardada");
    assert.equal(ui.correr("_pendiente()"), null);
    assert.equal(llamadas.length, 4);
});

test("el extra recién guardado conserva su lugar por servicio, orden y nombre aunque se desactive", () => {
    const { contexto } = interfaz(["servicios"]);
    const extras = [
        { id: 1, servicio_id: 4, nombre: "Barba", orden: 0, activo: true },
        { id: 2, servicio_id: 4, nombre: "Masaje", orden: 0, activo: true },
        { id: 3, servicio_id: 4, nombre: "Aceite", orden: 1, activo: true },
        { id: 4, servicio_id: 5, nombre: "Agua", orden: 0, activo: true },
    ];
    const guardados = contexto.conRegistroGuardado(extras, { ...extras[0], activo: false });
    assert.deepEqual(Array.from(guardados, e => e.id), [1, 2, 3, 4]);
    assert.equal(guardados[0].activo, false);
    const nuevos = contexto.conRegistroGuardado(guardados, { id: 5, servicio_id: 4, nombre: "Gel", activo: true });
    assert.deepEqual(Array.from(nuevos, e => e.id), [1, 5, 2, 3, 4]);
});
