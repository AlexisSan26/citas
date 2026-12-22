import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const frontend = readFileSync("web/js/cita.js", "utf8");
const social = readFileSync("functions/[slug].js", "utf8");

function extraerFuncion(origen, inicio, fin) {
    const a = origen.indexOf(inicio);
    const b = origen.indexOf(fin, a);
    assert.notEqual(a, -1, `No se encontró ${inicio}`);
    assert.notEqual(b, -1, `No se encontró ${fin}`);
    return origen.slice(a, b);
}

const api = "https://agenda-ya-api-epsh.onrender.com";
const frontendContext = { API_URL: api, URL };
vm.runInNewContext(
    extraerFuncion(frontend, "function _urlImagen", "function aplicarApariencia"),
    frontendContext
);
const socialContext = { URL };
vm.runInNewContext(
    extraerFuncion(social, "function urlImagenNegocio", "async function conVistaPrevia"),
    socialContext
);

const validas = [
    "/publico/negocio-demo/imagen/logo?v=1234abcd",
    "/publico/negocio-demo/imagen/portada?v=1234abcd",
    `${api}/publico/negocio-demo/imagen/logo?v=1234abcd`,
];

const invalidas = [
    "https://evil.example/publico/negocio-demo/imagen/logo",
    "http://agenda-ya-api-epsh.onrender.com/publico/negocio-demo/imagen/logo",
    "https://usuario:clave@agenda-ya-api-epsh.onrender.com/publico/negocio-demo/imagen/logo",
    "https://agenda-ya-api-epsh.onrender.com/otro/imagen/logo",
    "/publico/negocio-demo/imagen/archivo",
    "/publico/../admin",
    "javascript:alert(1)",
    "",
    null,
    123,
];

test("frontend: permite solo rutas de logo/portada del API propio", () => {
    for (const url of validas) {
        assert.ok(frontendContext._urlImagen(url), `Debió aceptar: ${url}`);
    }
    for (const url of invalidas) {
        assert.equal(frontendContext._urlImagen(url), null, `Debió rechazar: ${url}`);
    }
});

test("Open Graph: permite solo rutas de logo/portada del API propio", () => {
    for (const url of validas) {
        assert.ok(socialContext.urlImagenNegocio(url, api), `Debió aceptar: ${url}`);
    }
    for (const url of invalidas) {
        assert.equal(socialContext.urlImagenNegocio(url, api), null, `Debió rechazar: ${url}`);
    }
});
