import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";
import { onRequest as negocio, RESERVADOS } from "../functions/[slug].js";
import { onRequest as login } from "../functions/negocio/[[slug]].js";
import { onRequest as inicio } from "../functions/index.js";
import { onRequest as cuenta } from "../functions/cuenta/[[ruta]].js";
import { onRequest as manifiesto } from "../functions/[slug]/manifest.webmanifest.js";

const agenda = "https://agenda.sancodex.com";
const citas = "https://citas.sancodex.com";
const entorno = url => ({
    request: new Request(url),
    params: { slug: new URL(url).pathname.split("/")[1] },
    env: { ASSETS: { fetch: async r => {
        const ruta = new URL(r.url || r).pathname;
        if (ruta === "/manifest.webmanifest") return new Response(readFileSync("web" + ruta));
        return new Response(ruta, { headers: { "Content-Type": "text/html" } });
    } } },
    next: () => new Response("estático"),
});

test("un slug sirve el panel o la reserva según el dominio, con protección de iframe", async () => {
    for (const [host, pagina] of [[agenda, "/panel"], [citas, "/cita"]]) {
        const r = await negocio(entorno(host + "/el-filo"));
        assert.equal(await r.text(), pagina);
        assert.equal(r.headers.get("X-Frame-Options"), "SAMEORIGIN");
        for (const ruta of ["/negocio/el-filo", "/negocio/el-filo/", "/negocio/el-filo/manifest.webmanifest"]) {
            const retirada = await login(entorno(host + ruta));
            assert.equal(retirada.status, 404);
            assert.equal(retirada.headers.get("Location"), null);
        }
    }
    assert.equal(await (await login(entorno(agenda + "/negocio"))).text(), "/panel");
    for (const slug of RESERVADOS.filter(s => !["negocio", "cita"].includes(s))) {
        assert.equal(await (await negocio(entorno(agenda + "/" + slug))).text(), "estático");
    }
});

test("el dominio incorrecto conserva los parámetros y no sustituye el fragmento del navegador", async () => {
    for (const [fn, desde, hasta] of [
        [inicio, citas + "/", agenda + "/"],
        [login, citas + "/negocio", agenda + "/negocio"],
        [cuenta, citas + "/cuenta/activar.html", agenda + "/cuenta/activar.html"],
        [negocio, citas + "/admin", agenda + "/admin"],
        [negocio, citas + "/panel.html", agenda + "/panel.html"],
        [negocio, agenda + "/cita.html", citas + "/cita.html"],
        [negocio, agenda + "/salon/", agenda + "/salon"],
        [manifiesto, citas + "/salon/manifest.webmanifest", agenda + "/salon/manifest.webmanifest"],
    ]) {
        const consulta = "?n=salon&origen=uno%20dos&x=1&x=2";
        const r = await fn(entorno(desde + consulta));
        assert.equal(r.status, 302);
        assert.equal(r.headers.get("Location"), hasta + consulta);
    }
    const previa = await negocio(entorno(agenda + "/cita?vista_previa=1"));
    assert.equal(await previa.text(), "estático");
    const ruta = "/salon?origen=qr";
    const directa = await negocio(entorno(agenda + ruta + "&t=abc"));
    assert.equal(directa.headers.get("Location"), citas + ruta + "&t=abc");
    const privada = ruta + "#t=" + "a".repeat(32);
    const location = new URL(agenda + privada);
    location.replace = destino => { location.href = destino; };
    let cambio;
    const window = { addEventListener(evento, fn) { if (evento === "hashchange") cambio = fn; } };
    vm.runInNewContext(readFileSync("web/js/destino-cita.js", "utf8"), { location, URLSearchParams, window });
    assert.equal(location.href, citas + privada);
    location.href = agenda + privada;
    cambio();
    assert.equal(location.href, citas + privada);
});

test("el manifiesto abre el negocio con y sin logo y si la API falla", async t => {
    for (const datos of [{ logo_url: "/publico/salon/imagen/logo?v=1", nombre: "Salón" }, {}, null]) {
        t.mock.method(globalThis, "fetch", async () => datos ? Response.json(datos) : Response.error());
        const r = await manifiesto(entorno(agenda + "/salon/manifest.webmanifest"));
        const m = await r.json();
        assert.equal(m.start_url, "/salon");
        assert.equal(m.id, "/salon");
        assert.equal(m.scope, "/");
        assert.equal(m.icons.length, 3);
        if (datos?.logo_url) assert.match(m.icons[2].src, /icono\/512\?v=1&icono=2&maskable=true$/);
        t.mock.restoreAll();
    }
});

test("el panel genera QR y WhatsApp públicos y el admin copia ambos enlaces e invitación", async () => {
    const nodos = {};
    const document = { getElementById: id => nodos[id] ??= { dataset: {} } };
    const window = { location: new URL(agenda + "/salon") };
    const imagen = {};
    const QRCode = function(el, opciones) {
        el.qr = opciones.text;
        el.querySelector = selector => selector === "img" ? imagen : null;
    };
    QRCode.CorrectLevel = { M: 0 };
    const panel = vm.createContext({ window, document, URL, QRCode });
    for (const js of ["api", "enlace"]) vm.runInContext(readFileSync("web/js/" + js + ".js", "utf8"), panel);
    panel.abrirEnlace({ slug: "salon", nombre_negocio: "Salón" });
    assert.equal(imagen.alt, "");
    assert.equal(nodos["enlace-qr"].ariaHidden, "true");
    assert.equal(nodos["enlace-qr"].qr, citas + "/salon");
    assert.ok(new URL(nodos["enlace-wa"].href).searchParams.get("text").endsWith(citas + "/salon"));

    let copiado;
    const admin = vm.createContext({ window, document, localStorage: { getItem: () => null },
        navigator: { clipboard: { writeText: texto => { copiado = texto; } } } });
    vm.runInContext(readFileSync("web/js/admin.js", "utf8"), admin);
    admin.abrirModal = admin.mostrarToast = () => {};
    admin.mostrarInvitacion({ nombre: "Salón", email: "test@example.org", slug: "Salon" }, "prueba");
    await admin.copiarDatos();
    assert.ok(copiado.includes(agenda + "/cuenta/activar.html#invitacion=prueba"));
    assert.ok(copiado.includes(agenda + "/salon"));
    assert.ok(copiado.includes(citas + "/salon"));
});

test("A12: ningún host sin configurar consulta el backend real", async t => {
    const llamadas = [];
    t.mock.method(globalThis, "fetch", async url => { llamadas.push(url); return Response.error(); });
    const origen = "https://ensayo.pages.dev";
    for (const api of [undefined, "https://agenda-ya-api-epsh.onrender.com", "https://agenda-ya-api-epsh.onrender.com.",
            "https://usuario@pruebas.example", "http://pruebas.example", "https://pruebas.example/otra"]) {
        const ctx = entorno(origen + "/salon");
        ctx.env.API_URL = api;
        ctx.env.PREVIEW_ORIGIN = origen;
        ctx.request.headers.set("User-Agent", "WhatsApp");
        assert.equal((await negocio(ctx)).status, 403);
        assert.equal((await manifiesto(ctx)).status, 403);
    }
    assert.deepEqual(llamadas, []);
});

test("A12: navegador, vista social e iconos usan la misma API sintética", async t => {
    const { onRequest: configurar } = await import("../functions/entorno.js.js");
    const origen = "https://ensayo.pages.dev", api = "https://sintetica.example";
    const ctx = entorno(origen + "/salon");
    ctx.env.PREVIEW_ORIGIN = origen;
    ctx.env.API_URL = api;
    const llamadas = [];
    globalThis.HTMLRewriter = class { on() { return this; } transform(r) { return r; } };
    t.after(() => { delete globalThis.HTMLRewriter; });
    const pedir = async (url, opciones) => {
        llamadas.push(url);
        assert.equal(opciones.redirect, llamadas.length <= 2 ? "manual" : "error");
        return Response.json({});
    };
    t.mock.method(globalThis, "fetch", pedir);
    ctx.request.headers.set("User-Agent", "WhatsApp");
    await negocio(ctx);
    await manifiesto(ctx);
    const respuesta = configurar(ctx);
    assert.equal(respuesta.headers.get("Cache-Control"), "no-store");
    const script = await respuesta.text();
    const location = new URL(origen + "/salon");
    const window = { location, addEventListener() {} };
    const sandbox = vm.createContext({ location, window, URL, fetch: pedir, document: {addEventListener() {}} });
    vm.runInContext(script, sandbox);
    Object.assign(sandbox, {AbortController, setTimeout, clearTimeout});
    vm.runInContext(readFileSync("web/js/peticion.js", "utf8"), sandbox);
    vm.runInContext(readFileSync("web/js/cita.js", "utf8"), sandbox);
    await sandbox.apiPublica("/publico/salon");
    assert.equal(new URL(sandbox.urlDeNegocio("salon")).origin, origen);
    assert.deepEqual(llamadas, Array(3).fill(api + "/publico/salon"));
    for (const archivo of ["api", "admin"]) {
        const panel = vm.createContext({ location, window: { location, fetch: pedir, addEventListener() {} },
            URL, fetch: pedir, document: { addEventListener() {} }, localStorage: { getItem: () => null } });
        vm.runInContext(script, panel);
        Object.assign(panel, {AbortController, setTimeout, clearTimeout});
        vm.runInContext(readFileSync("web/js/peticion.js", "utf8"), panel);
        vm.runInContext(readFileSync("web/js/" + archivo + ".js", "utf8"), panel);
        panel.fetch = panel.window.fetch;
        await panel.api("/" + archivo);
        assert.equal(llamadas.at(-1), api + "/" + archivo);
        assert.equal(new URL((panel.enlaceClientes || panel.urlDeNegocio)("salon")).origin, origen);
    }
    assert.throws(() => vm.runInNewContext(script, { location: new URL(agenda) }));
    assert.equal(configurar(entorno("https://otro.pages.dev/entorno.js")).status, 403);
    for (const host of [agenda, citas]) {
        const prod = await configurar(entorno(host + "/entorno.js")).text();
        assert.equal(vm.runInNewContext(prod + "\nAPI_URL", { location: new URL(host) }),
            "https://agenda-ya-api-epsh.onrender.com");
    }
    for (const pagina of ["cita", "panel", "admin", "cuenta/activar"]) {
        const html = readFileSync("web/" + pagina + ".html", "utf8");
        assert.match(html, /src="\/entorno\.js"[\s\S]*src="\/?js\/(api|admin|cita)\.js(?:\?[^"]+)?"/);
    }
    const local = readFileSync("web/entorno.js", "utf8") + "\nAPI_URL";
    assert.equal(vm.runInNewContext(local, { location: new URL("http://localhost:5500") }), "http://127.0.0.1:8000");
    assert.throws(() => vm.runInNewContext(local, { location: new URL("https://10.ejemplo.org") }));
});

test("B02 · Accesos, reservas y enlaces privados fuera del índice, portada disponible", async () => {
    for (const pagina of ["panel", "admin", "cita", "cuenta/activar", "cuenta/recuperar"]) {
        assert.match(readFileSync("web/" + pagina + ".html", "utf8"), /name="robots" content="noindex, nofollow"/);
    }
    for (const [fn, url] of [[login, agenda + "/negocio"], [negocio, agenda + "/barberia"],
        [negocio, citas + "/barberia"], [negocio, citas + "/barberia?t=prueba"],
        [negocio, agenda + "/admin"], [negocio, agenda + "/panel.html"],
        [negocio, citas + "/cita"], [cuenta, agenda + "/cuenta/activar"], [inicio, agenda + "/"]]) {
        const ctx = entorno(url);
        ctx.next = () => new Response("html", {headers: {"Content-Type": "text/html"}});
        const r = await fn(ctx);
        assert.equal(r.status, 200, url);
        assert.equal(r.headers.get("X-Robots-Tag"), fn === inicio && url === agenda + "/" ? null : "noindex, nofollow, noarchive", url);
    }
});
