import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const codigo = readFileSync(new URL("../web/js/cache-panel.js", import.meta.url), "utf8");
const servicios = "/panel/servicios";
const extras = "/panel/servicios/extras";
const equipo = "/panel/prestadores";
const horarios = "/panel/prestadores/4/horarios";
const apariencia = "/panel/apariencia";
const ficha = { nombre_negocio: "Estudio Norte", slug: "norte", logo_url: "/publico/norte/imagen/logo" };
const token = id => `x.${Buffer.from(JSON.stringify({ id_usuario: id })).toString("base64url")}.x`;

function respuestaPendiente() {
    let resolve;
    const promise = new Promise(resolver => { resolve = resolver; });
    return { promise, resolve };
}

function preparar() {
    const respuestas = new Map();
    const llamadas = [];
    const storage = new Map([["citas_token", token(1)]]);
    let ahora = 0;
    const contexto = vm.createContext({
        atob,
        TOKEN_KEY: "citas_token",
        Date: { now: () => ahora },
        localStorage: {
            get length() { return storage.size; },
            key: i => [...storage.keys()][i],
            getItem: clave => storage.get(clave) ?? null,
            setItem: (clave, valor) => storage.set(clave, valor),
            removeItem: clave => storage.delete(clave),
        },
        async api(ruta, metodo = "GET") {
            llamadas.push([metodo, ruta]);
            return respuestas.get(`${metodo} ${ruta}`)?.();
        },
    });
    const ejecutar = codigo => vm.runInContext(codigo, contexto);
    ejecutar(codigo);
    ejecutar("iniciarCachePanel(localStorage.getItem(TOKEN_KEY))");
    return {
        contexto, ejecutar, respuestas, llamadas, storage,
        adelantar: ms => { ahora += ms; },
        leer: (ruta, opciones) => contexto.leerCachePanel(ruta, opciones),
    };
}

test("valida /yo en cada arranque y persiste solo la ficha pública del usuario", async () => {
    const caso = preparar();
    caso.respuestas.set("GET /yo", () => ({ ...ficha, email: "dueno@example.org", telefono: "123" }));
    await caso.leer("/yo", { forzar: true });
    assert.deepEqual(JSON.parse(caso.storage.get("citas_ficha:1")), ficha);
    assert.deepEqual([...caso.storage.keys()], ["citas_token", "citas_ficha:1"]);

    caso.ejecutar("sesionCachePanel = null");
    const sesion = caso.contexto.iniciarCachePanel(token(1));
    assert.equal(caso.contexto.fichaGuardadaPanel(sesion).slug, ficha.slug);
    await caso.leer("/yo", { forzar: true });
    assert.deepEqual(caso.llamadas, [["GET", "/yo"], ["GET", "/yo"]]);
});

test("el cierre elimina la ficha persistente y deja de exponer las entradas en memoria", async () => {
    const caso = preparar();
    caso.respuestas.set("GET /yo", () => ficha);
    caso.respuestas.set(`GET ${servicios}`, () => [{ id: 1 }]);
    await caso.leer("/yo");
    await caso.leer(servicios);
    caso.contexto.cerrarCachePanel();
    caso.storage.delete("citas_token");
    assert.equal(caso.storage.size, 0);
    assert.equal(caso.contexto.fichaPanel(), null);
    assert.equal(caso.contexto.datoCachePanel(servicios), undefined);
    await assert.rejects(caso.leer(servicios), /Sesión expirada/);
});

test("al cambiar de cuenta borra la ficha anterior y vuelve a consultar el catálogo", async () => {
    const caso = preparar();
    caso.respuestas.set("GET /yo", () => ficha);
    caso.respuestas.set(`GET ${servicios}`, () => [{ id: 1 }]);
    await caso.leer("/yo");
    await caso.leer(servicios);
    caso.storage.set("citas_token", token(2));
    const sesion = caso.contexto.iniciarCachePanel(token(2));
    assert.equal(caso.contexto.fichaGuardadaPanel(sesion), null);
    assert.equal(caso.contexto.datoCachePanel(servicios), undefined);
    assert.equal(caso.storage.has("citas_ficha:1"), false);
    caso.respuestas.set("GET /yo", () => ({ ...ficha, slug: "sur" }));
    caso.respuestas.set(`GET ${servicios}`, () => [{ id: 2 }]);
    await caso.leer("/yo");
    assert.equal(JSON.parse(caso.storage.get("citas_ficha:2")).slug, "sur");
    assert.deepEqual(await caso.leer(servicios), [{ id: 2 }]);
});

test("deduplica lecturas concurrentes y deja pintar el dato de más de 60 s mientras lo actualiza", async () => {
    const caso = preparar();
    const inicial = [{ id: 1 }];
    const actualizado = [{ id: 2 }];
    caso.respuestas.set(`GET ${servicios}`, () => inicial);
    const primera = caso.leer(servicios);
    assert.equal(caso.leer(servicios), primera);
    assert.equal(await primera, inicial);
    caso.adelantar(60_000);
    assert.equal(await caso.leer(servicios), inicial);
    assert.equal(caso.llamadas.length, 1);

    caso.adelantar(1);
    caso.ejecutar("sesionCachePanel.onboarding = true");
    const nueva = respuestaPendiente();
    caso.respuestas.set(`GET ${servicios}`, () => nueva.promise);
    const refresco = caso.leer(servicios);
    assert.equal(caso.contexto.datoCachePanel(servicios), inicial);
    assert.equal(caso.leer(servicios, { forzar: true }), refresco);
    nueva.resolve(actualizado);
    assert.equal(await refresco, actualizado);
    assert.equal(caso.ejecutar("sesionCachePanel.onboarding"), null);
    assert.equal(caso.llamadas.length, 2);
});

test("un cambio confirmado invalida los datos relacionados según la ruta y la configuración inicial", async () => {
    const caso = preparar();
    const rutas = [equipo, servicios, extras, horarios, apariencia];
    for (const ruta of rutas) caso.respuestas.set(`GET ${ruta}`, () => []);
    const poblar = () => Promise.all(rutas.map(ruta => caso.leer(ruta)));
    for (const [ruta, afectados] of [
        ["/panel/servicios/variantes/7", [equipo, servicios, extras]],
        ["/panel/servicios/extras/8", [equipo, servicios, extras]],
        ["/panel/prestadores/4", [equipo, servicios, extras, horarios]],
        [horarios, [horarios]],
        [apariencia, [apariencia]],
        ["/panel/imagen/logo", [apariencia]],
        ["/panel/imagen/portada", [apariencia]],
    ]) {
        await poblar();
        caso.ejecutar("sesionCachePanel.onboarding = true");
        caso.respuestas.set(`PUT ${ruta}`, () => ({ mensaje: "Guardado" }));
        await caso.contexto.escribirPanel(ruta, "PUT", {});
        for (const dato of rutas) {
            assert.equal(caso.contexto.datoCachePanel(dato) === undefined, afectados.includes(dato), `${ruta} → ${dato}`);
        }
        assert.equal(caso.ejecutar("sesionCachePanel.onboarding"), null);
    }
});

test("un guardado fallido conserva los datos confirmados", async () => {
    const caso = preparar();
    const datos = [{ id: 4 }];
    caso.respuestas.set(`GET ${equipo}`, () => datos);
    caso.respuestas.set(`PUT ${equipo}/4`, () => { throw new Error("Guardado fallido"); });
    await caso.leer(equipo);
    caso.ejecutar("sesionCachePanel.onboarding = true");
    await assert.rejects(caso.contexto.escribirPanel(equipo + "/4", "PUT", {}), /Guardado fallido/);
    assert.equal(caso.contexto.datoCachePanel(equipo), datos);
    assert.equal(caso.ejecutar("sesionCachePanel.onboarding"), true);
});

test("una respuesta tardía de /yo no repuebla la ficha después del cierre o cambio de cuenta", async () => {
    for (const nuevaCuenta of [false, true]) {
        const caso = preparar();
        const tardia = respuestaPendiente();
        caso.respuestas.set("GET /yo", () => tardia.promise);
        const peticion = caso.leer("/yo");
        if (nuevaCuenta) {
            caso.storage.set("citas_token", token(2));
            caso.contexto.iniciarCachePanel(token(2));
            caso.respuestas.set("GET /yo", () => ({ ...ficha, slug: "sur" }));
            await caso.leer("/yo");
        } else {
            caso.contexto.cerrarCachePanel();
            caso.storage.delete("citas_token");
        }
        tardia.resolve(ficha);
        await assert.rejects(peticion, /Sesión expirada/);
        assert.equal(caso.storage.has("citas_ficha:1"), false);
        assert.equal(caso.contexto.fichaPanel()?.slug, nuevaCuenta ? "sur" : undefined);
    }
});

test("un GET anterior al guardado no restaura la versión que se invalidó", async () => {
    const caso = preparar();
    const tardia = respuestaPendiente();
    caso.respuestas.set(`GET ${servicios}`, () => tardia.promise);
    const anterior = caso.leer(servicios);
    caso.respuestas.set(`PUT ${servicios}/1`, () => ({}));
    await caso.contexto.escribirPanel(servicios + "/1", "PUT", {});
    caso.respuestas.set(`GET ${servicios}`, () => [{ nombre: "Actualizado" }]);
    tardia.resolve([{ nombre: "Anterior" }]);
    assert.deepEqual(await anterior, [{ nombre: "Actualizado" }]);
    assert.deepEqual(caso.contexto.datoCachePanel(servicios), [{ nombre: "Actualizado" }]);
});

test("citas, horas libres, recordatorios y números bloqueados se consultan siempre", async () => {
    const caso = preparar();
    const rutas = ["/panel/agenda?fecha=2030-01-01", "/panel/horas_libres", "/panel/recordatorios", "/panel/telefonos_bloqueados"];
    for (const ruta of rutas) {
        caso.respuestas.set(`GET ${ruta}`, () => []);
        await Promise.all([caso.leer(ruta), caso.leer(ruta)]);
        assert.equal(caso.contexto.datoCachePanel(ruta), undefined);
    }
    assert.deepEqual(caso.llamadas.map(([, ruta]) => ruta), rutas.flatMap(ruta => [ruta, ruta]));
});

test("desactivar un servicio usa el precio y duración vigentes aunque haya un refresco pendiente", async () => {
    const caso = preparar();
    const antiguo = { id: 3, nombre: "Corte", precio: 100, duracion_min: 30, activo: true };
    const actualizado = { ...antiguo, nombre: "Corte nuevo", precio: 180, duracion_min: 45 };
    const anterior = respuestaPendiente();
    caso.contexto.mostrarToast = () => {};
    caso.ejecutar(readFileSync(new URL("../web/js/servicios.js", import.meta.url), "utf8"));
    caso.contexto.mostrado = antiguo;
    caso.ejecutar("_servicios = [mostrado]; cargarServicios = () => {}");
    caso.respuestas.set(`GET ${servicios}`, () => anterior.promise);
    const refresco = caso.leer(servicios);
    let enviado;
    caso.contexto.api = async (ruta, metodo, carga) => {
        if (metodo === "PUT") {
            enviado = { ruta, ...carga };
            return {};
        }
        assert.equal(ruta, servicios);
        return [actualizado];
    };
    const cambio = caso.contexto.alternarServicio(antiguo.id);
    anterior.resolve([antiguo]);
    await Promise.all([refresco, cambio]);
    assert.deepEqual(enviado, {
        ruta: `${servicios}/3`, nombre: "Corte nuevo", precio: 180, duracion_min: 45, activo: false,
    });
});

test("desactivar equipo conserva asignaciones vigentes y evita repetir un cambio ya aplicado", async () => {
    const caso = preparar();
    const antiguo = { id: 4, nombre: "Sofía", activo: true, servicio_ids: [1] };
    let remoto = { ...antiguo, nombre: "Sofía R.", servicio_ids: [2, 3] };
    const escrituras = [];
    Object.assign(caso.contexto, {
        mostrarToast: () => {},
        mostrarAfectadas: () => {},
        confirm: () => true,
        mostrado: antiguo,
        async api(ruta, metodo, cuerpo) {
            if (metodo === "PUT") {
                escrituras.push({ ruta, ...cuerpo });
                remoto = { ...remoto, ...cuerpo };
                return {};
            }
            return [remoto];
        },
    });
    caso.ejecutar(readFileSync(new URL("../web/js/prestadores.js", import.meta.url), "utf8"));
    caso.ejecutar("_prestadores = [mostrado]; cargarPrestadores = () => {}");
    await caso.contexto.alternarPrestador(antiguo.id);
    await caso.contexto.alternarPrestador(antiguo.id);
    assert.deepEqual(escrituras, [
        { ruta: `${equipo}/4`, nombre: "Sofía R.", activo: false, servicio_ids: [2, 3] },
    ]);
});

test("números bloqueados descarta respuestas anteriores a un cierre o cambio de cuenta", async () => {
    for (const otraCuenta of [false, true]) {
        const caso = preparar();
        const anterior = respuestaPendiente();
        const lista = { innerHTML: "", textContent: "" };
        const ruta = "/panel/telefonos_bloqueados";
        Object.assign(caso.contexto, { document: { getElementById: () => lista }, esc: String });
        caso.ejecutar(readFileSync(new URL("../web/js/telefonos.js", import.meta.url), "utf8"));
        caso.respuestas.set(`GET ${ruta}`, () => anterior.promise);
        const peticion = caso.contexto.abrirTelefonos();
        caso.contexto.cerrarCachePanel();
        caso.storage.delete("citas_token");
        if (otraCuenta) {
            caso.storage.set("citas_token", token(2));
            caso.contexto.iniciarCachePanel(token(2));
            caso.respuestas.set(`GET ${ruta}`, () => [{ id: 8, telefono: "2220000000", motivo: "Cuenta actual" }]);
            await caso.contexto.abrirTelefonos();
        }
        anterior.resolve([{ id: 7, telefono: "1110000000", motivo: "Cuenta anterior" }]);
        await peticion;
        const esperados = otraCuenta ? [8] : [];
        assert.deepEqual(Array.from(caso.ejecutar("_telefonosBloqueados"), t => t.id), esperados);
        assert.doesNotMatch(lista.innerHTML, /Cuenta anterior/);
        if (otraCuenta) assert.match(lista.innerHTML, /Cuenta actual/);
    }
});
