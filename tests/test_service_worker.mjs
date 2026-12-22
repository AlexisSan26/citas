import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync("web/sw.js", "utf8");
const inicio = source.indexOf("function destinoNotificacion");
const fin = source.indexOf("// Al tocar el aviso", inicio);
assert.notEqual(inicio, -1, "No se encontró destinoNotificacion");
assert.notEqual(fin, -1, "No se encontró el final de destinoNotificacion");

const contexto = { URL, self: { location: { origin: "https://agenda-ya.pages.dev" } } };
vm.runInNewContext(source.slice(inicio, fin), contexto);

 test("service worker: permite solo rutas del panel en el mismo origen", () => {
    assert.equal(contexto.destinoNotificacion("/negocio"), "/negocio");
    assert.equal(contexto.destinoNotificacion("/negocio/mi-barberia"), "/negocio/mi-barberia");
    assert.equal(contexto.destinoNotificacion("https://agenda-ya.pages.dev/negocio/mi-barberia"), "/negocio/mi-barberia");
});

test("service worker: rechaza destinos externos y rutas ajenas", () => {
    for (const valor of [
        "https://evil.example/phishing",
        "//evil.example/negocio",
        "javascript:alert(1)",
        "/admin",
        "/negocio/../admin",
        "/negocio/%2e%2e/admin",
        "https://agenda-ya.pages.dev/negocio/mi-barberia?redirect=https://evil.example",
        null,
        42,
    ]) {
        assert.equal(contexto.destinoNotificacion(valor), "/negocio", String(valor));
    }
});
