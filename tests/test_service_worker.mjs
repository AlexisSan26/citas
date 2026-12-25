import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync("web/sw.js", "utf8");
const inicio = source.indexOf("function esRutaPanel");
const fin = source.indexOf("// Al tocar el aviso", inicio);
assert.notEqual(inicio, -1, "No se encontró destinoNotificacion");
assert.notEqual(fin, -1, "No se encontró el final de destinoNotificacion");

const contexto = { URL, self: { location: { origin: "https://agenda.sancodex.com" } } };
vm.runInNewContext(source.slice(inicio, fin), contexto);

test("service worker: permite solo rutas del panel en el mismo origen", () => {
    assert.equal(contexto.destinoNotificacion("/negocio"), "/negocio");
    assert.equal(contexto.destinoNotificacion("/mi-barberia"), "/mi-barberia");
    assert.equal(contexto.destinoNotificacion("https://agenda.sancodex.com/mi-barberia"), "/mi-barberia");
});

test("service worker: rechaza destinos externos y rutas ajenas", () => {
    for (const valor of [
        "https://evil.example/phishing",
        "//evil.example/negocio",
        "javascript:alert(1)",
        "/admin", "/negocio/viejo", "/cuenta", "/panel", "/app", "/icons", "/cita",
        "https://citas.sancodex.com/mi-barberia",
        "/negocio/../admin",
        "/negocio/%2e%2e/admin",
        null,
        42,
    ]) {
        assert.equal(contexto.destinoNotificacion(valor), "/negocio", String(valor));
    }
});

function montarWorker(ventanas) {
    const handlers = {};
    const aperturas = [];
    const avisos = [];
    const self = {
        location: contexto.self.location,
        addEventListener: (tipo, fn) => { handlers[tipo] = fn; },
        clients: { matchAll: async () => ventanas, openWindow: async url => aperturas.push(url) },
        registration: { showNotification: async (titulo, datos) => avisos.push({titulo, datos}) },
    };
    vm.runInNewContext(source, { URL, self });
    async function evento(tipo, datos) {
        const tareas = [];
        handlers[tipo]({ ...datos, waitUntil: tarea => tareas.push(tarea) });
        await Promise.all(tareas);
    }
    return { evento, aperturas, avisos };
}

test("service worker: enfoca el panel correcto y conserva la reserva pública", async () => {
    const base = contexto.self.location.origin;
    const acciones = [];
    const ventanas = ["/admin", "/otro", "/mi-barberia"].map(ruta => ({
        url: base + ruta,
        focus: async () => acciones.push(ruta),
        navigate: async () => assert.fail("La ventana correcta ya existe"),
    }));
    const worker = montarWorker(ventanas);
    await worker.evento("notificationclick", { notification: { close() {}, data: { url: "/mi-barberia" } } });
    assert.deepEqual(acciones, ["/mi-barberia"]);
    assert.deepEqual(worker.aperturas, []);
});

test("service worker: abre otro panel si la navegación falla y actualiza solo el panel", async () => {
    const base = contexto.self.location.origin;
    const mensajes = [];
    const worker = montarWorker([
        { url: "https://citas.sancodex.com/barberia", postMessage: () => assert.fail("La página pública no recibe mensajes del panel") },
        { url: base + "/viejo", postMessage: texto => mensajes.push(texto),
            focus: async () => assert.fail("El panel apunta a otro negocio"),
            navigate: async () => { throw new Error("Se cerró la ventana"); } },
    ]);
    await worker.evento("push", { data: { json: () => ({ titulo: "Cita cancelada" }) } });
    assert.equal(worker.avisos[0].titulo, "Cita cancelada");
    assert.deepEqual(mensajes, ["cita-nueva"]);
    await worker.evento("notificationclick", { notification: { close() {}, data: { url: "/otro" } } });
    assert.deepEqual(worker.aperturas, [base + "/otro"]);
});
