import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const frontend = readFileSync("web/js/cita.js", "utf8");
const social = readFileSync("functions/[slug].js", "utf8");

function extraerFuncion(origen, inicio, fin) {
    const a = origen.indexOf(inicio);
    const b = fin ? origen.indexOf(fin, a) : origen.length;
    assert.notEqual(a, -1, `No se encontró ${inicio}`);
    if (fin) assert.notEqual(b, -1, `No se encontró ${fin}`);
    return origen.slice(a, b).replace(/^export\\s+/, "");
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


const security = readFileSync("functions/_security-headers.js", "utf8");
const securityContext = { Response };
vm.runInNewContext(
    extraerFuncion(security, "export function protegerRespuestaHtml", ""),
    securityContext
);

test("Pages Functions: aplica cabeceras solo a HTML y conserva respuesta", async () => {
    const original = new Response("<h1>Agenda Ya</h1>", {
        status: 201,
        statusText: "Created",
        headers: {
            "Content-Type": "text/html; charset=utf-8",
            "Cache-Control": "public, max-age=60",
            "ETag": '"abc123"',
        },
    });

    const protegida = securityContext.protegerRespuestaHtml(original);
    assert.notEqual(protegida, original);
    assert.equal(protegida.status, 201);
    assert.equal(protegida.statusText, "Created");
    assert.equal(protegida.headers.get("Content-Type"), "text/html; charset=utf-8");
    assert.equal(protegida.headers.get("Cache-Control"), "public, max-age=60");
    assert.equal(protegida.headers.get("ETag"), '"abc123"');
    assert.equal(protegida.headers.get("X-Content-Type-Options"), "nosniff");
    assert.equal(protegida.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin");
    assert.equal(protegida.headers.get("X-Frame-Options"), "SAMEORIGIN");
    assert.equal(protegida.headers.get("Permissions-Policy"), "camera=(), microphone=(), geolocation=()");
    assert.equal(await protegida.text(), "<h1>Agenda Ya</h1>");
});

test("Pages Functions: deja JSON y redirects intactos", () => {
    const json = new Response('{"ok":true}', {
        headers: { "Content-Type": "application/manifest+json" },
    });
    const redirect = Response.redirect("https://agenda.example/negocio");
    assert.equal(securityContext.protegerRespuestaHtml(json), json);
    assert.equal(securityContext.protegerRespuestaHtml(redirect), redirect);
});
