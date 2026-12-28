import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const archivo = readFileSync(new URL("../web/js/notificaciones.js", import.meta.url), "utf8");
const inicio = archivo.indexOf("async function quitarAvisosDeEsteDispositivo(token) {");
const fin = archivo.indexOf("\n}\n// Al entrar al panel", inicio);
assert.notEqual(inicio, -1, "debe existir la función de cierre push");
assert.notEqual(fin, -1, "debe poder aislarse la función sin ejecutar el resto del panel");
const funcion = archivo.slice(inicio, fin + 2);

function preparar({ token = "jwt-valido", errorRed = false, soportado = true } = {}) {
    const eventos = [];
    const sub = {
        endpoint: "https://push.example/dispositivo",
        async unsubscribe() { eventos.push("unsubscribe"); return true; },
    };
    const contexto = {
        API_URL: "https://api.example",
        _avisosSoportados: () => soportado,
        _suscripcionActual: async () => sub,
        originalFetch: async (url, opciones) => {
            eventos.push("fetch");
            contexto.peticion = { url, opciones };
            if (errorRed) throw new Error("sin conexión");
            return { ok: true };
        },
        eventos,
    };
    vm.runInNewContext(funcion, contexto);
    return { ejecutar: () => contexto.quitarAvisosDeEsteDispositivo(token), contexto, eventos };
}

test("cierra la suscripción local aunque no haya token", async () => {
    const caso = preparar({ token: null });
    await caso.ejecutar();
    assert.deepEqual(caso.eventos, ["unsubscribe"]);
});

test("cierra la suscripción local aunque falle la petición al servidor", async () => {
    const caso = preparar({ errorRed: true });
    await assert.doesNotReject(caso.ejecutar());
    assert.deepEqual(caso.eventos, ["unsubscribe", "fetch"]);
    assert.equal(caso.contexto.peticion.opciones.keepalive, true);
    assert.equal(caso.contexto.peticion.opciones.headers.Authorization, "Bearer jwt-valido");
});

test("revoca primero localmente y después solicita la baja remota", async () => {
    const caso = preparar();
    await caso.ejecutar();
    assert.deepEqual(caso.eventos, ["unsubscribe", "fetch"]);
    assert.equal(caso.contexto.peticion.url, "https://api.example/panel/push/desuscribir");
    assert.equal(
        JSON.parse(caso.contexto.peticion.opciones.body).endpoint,
        "https://push.example/dispositivo",
    );
});

test("no intenta acceder a la suscripción si el navegador no soporta push", async () => {
    const caso = preparar({ soportado: false });
    await caso.ejecutar();
    assert.deepEqual(caso.eventos, []);
});

test("M11: la suscripción local no basta para mostrar avisos sincronizados", async () => {
    const nodos = {};
    const campo = id => nodos[id] ??= { dataset: {}, querySelector: () => campo("etiqueta") };
    const sub = {endpoint: "https://push.example/dispositivo", toJSON: () => ({})};
    const contexto = { document: { getElementById: campo }, window: { PushManager: {}, Notification: {} },
        Notification: {permission: "granted"}, navigator: {serviceWorker: {
            getRegistration: async () => ({pushManager: {getSubscription: async () => sub}}) }},
        sesionCachePanel: {}, cachePanelVigente: () => true, mostrarToast() {},
        api: async () => {throw Error("Sin red");} };
    vm.runInNewContext(archivo, contexto);
    await contexto.sincronizarAvisos();
    assert.equal(campo("menu-avisos").dataset.activos, "");
    assert.match(campo("estado-avisos").textContent, /pendiente/);
    assert.ok(campo("probar-avisos").hidden);
    contexto.api = async () => ({configurado:true});
    await contexto.sincronizarAvisos();
    assert.equal(campo("menu-avisos").dataset.activos, "1");
    assert.equal(campo("probar-avisos").hidden, false);
});
