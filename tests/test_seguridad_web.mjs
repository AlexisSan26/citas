import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const script = nombre => readFileSync(`web/js/${nombre}.js`, "utf8");
const token = "a".repeat(32);

function pagina(url) {
    const location = new URL(url);
    const window = { location, addEventListener() {},
        history: { replaceState(_a, _b, ruta) { location.href = new URL(ruta, location).href; } } };
    const contexto = vm.createContext({ URL, URLSearchParams, window, document: { addEventListener() {}, querySelectorAll: () => [] } });
    vm.runInContext(script("hora"), contexto);
    vm.runInContext(script("cita"), contexto);
    return contexto;
}

test("enlaces nuevos sin query y compatibilidad con enlaces previos", () => {
    const contexto = pagina("https://citas.sancodex.com/salon?t=" + token);
    const enlace = contexto.enlaceMiCita("salon", token);
    assert.equal(enlace, "https://citas.sancodex.com/salon#t=" + token);
    assert.equal(contexto._leerUrl().token, token);
    assert.equal(contexto.window.location.href, enlace);
    assert.equal(pagina(enlace)._leerUrl().token, token);
    const local = pagina("http://localhost:5500/cita.html?n=salon&t=" + token);
    assert.equal(local._leerUrl().slug, "salon");
    assert.equal(local.window.location.search, "?n=salon");
    assert.equal(local.enlaceMiCita("salon", token), local.window.location.href);
});

test("solo se admiten tokens de cita completos, también en almacenamiento local", () => {
    const contexto = pagina("https://citas.sancodex.com/salon");
    contexto.localStorage = { getItem: () => JSON.stringify(["../yo", "x", token, null, token + "/"]) };
    vm.runInContext(script("mis-citas"), contexto);
    assert.deepEqual([...contexto._leerCitas("salon")], [token]);
    assert.throws(() => contexto.enlaceMiCita("salon", "../yo"));
});

test("el aviso al negocio no comparte el enlace privado del cliente", () => {
    const contexto = pagina("https://citas.sancodex.com/salon");
    const nodos = {};
    contexto.document.getElementById = id => nodos[id] ??= { addEventListener() {}, classList: { remove() {} } };
    contexto.guardarMiCita = () => {};
    vm.runInContext(script("cita-confirmar"), contexto);
    vm.runInContext('_slug = "salon"; mostrarVista = () => {};', contexto);
    contexto.mostrarListo({ token, fecha: "2030-01-01", hora_inicio: "12:00", whatsapp_negocio: "522281112233" });
    assert.equal(nodos["listo-enlace"].href, "https://citas.sancodex.com/salon#t=" + token);
    assert.ok(!decodeURIComponent(nodos["btn-whatsapp"].href).includes(token));
});

test("el JWT queda restringido a rutas privadas del origen exacto", async () => {
    const peticiones = [];
    const window = { location: new URL("http://localhost:5500/panel.html"),
        fetch: async (url, opciones) => { peticiones.push(opciones); return { status: 200 }; } };
    vm.runInNewContext(script("api"), { window, URL, Headers, API_URL: "http://127.0.0.1:8000", localStorage: { getItem: () => "sesion" } });
    const base = "http://127.0.0.1:8000";
    for (const ruta of ["/yo", "/yo/password", "/panel/agenda"]) {
        await window.fetch(base + ruta);
        assert.equal(peticiones.pop().headers.get("Authorization"), "Bearer sesion");
    }
    for (const ruta of ["/login", "/panel/../publico/uno", "/auth/google", "/panelista", "@otro.example/panel"]) {
        await window.fetch(base + ruta);
        assert.equal(peticiones.pop().headers, undefined);
    }
});

test("el registro envía el estado de aceptación como booleano", async () => {
    let enviar, cuerpo;
    const control = { focus() {}, addEventListener() {}, classList: { add() {} } };
    const formulario = { slug: control, querySelector: () => control, elements: { confirma_condiciones: { checked: true }, acepta_privacidad: { checked: true } },
        addEventListener: (evento, fn) => { if (evento === "submit") enviar = fn; } };
    const contexto = {
        llenarZonas() {},
        document: { createElement: () => formulario, querySelector: () => ({ ...control, after() {} }) },
        API_URL: "https://api.example", FormData: class extends Map { constructor() { super(); } },
        originalFetch: async (_url, opciones) => { cuerpo = JSON.parse(opciones.body); return { ok: false, json: () => ({}) }; }
    };
    Object.assign(contexto, { AbortController, setTimeout, clearTimeout });
    vm.runInNewContext(script("peticion") + "\n" + script("registro"), contexto);
    contexto.mostrarRegistro("credencial");
    assert.match(formulario.innerHTML, /name="acepta_privacidad" required/);
    for (const checked of [true, false]) {
        formulario.elements.acepta_privacidad.checked = checked;
        await enviar({ preventDefault() {} });
        assert.equal(cuerpo.acepta_privacidad, checked);
        assert.equal(cuerpo.confirma_condiciones, true);
        assert.equal(cuerpo.condiciones_version, "2026-12-29-borrador");
        assert.equal(cuerpo.aviso_version, "2026-12-29-borrador");
    }
});

test("el superadmin limpia las contraseñas al cerrar el formulario o salir", () => {
    const nodos = {};
    const campo = { value: "temporal" };
    const modal = { id: "modal-alta", classList: { remove() {} }, querySelectorAll: () => [campo] };
    nodos[modal.id] = modal;
    nodos.filtros = { reset() { this.limpio = true; } };
    const contexto = {
        window: { location: new URL("https://agenda.example/admin") },
        localStorage: { getItem: () => null, removeItem() {} },
        document: { querySelectorAll: () => [modal],
            getElementById: id => nodos[id] ??= { classList: { remove() {} } } }
    };
    vm.runInNewContext(script("admin"), contexto);
    contexto.cerrarModal(modal.id);
    assert.equal(campo.value, "");
    campo.value = "temporal";
    nodos["listo-texto"] = { value: "contraseña temporal" };
    contexto.cerrarSesion();
    assert.equal(campo.value, "");
    assert.equal(nodos["listo-texto"].value, "");
    assert.equal(nodos.filtros.limpio, true);
});

test("M01: solo el aviso de cita movida incluye el enlace privado", async () => {
    const nodos = {};
    const contexto = vm.createContext({
        document: { getElementById: id => nodos[id] ??= {} }, URL,
        fichaPanel: () => ({ slug: "salon" }), urlDeNegocio: () => "https://citas.sancodex.com/salon",
        fechaLarga: String, abrirModal() {},
    });
    vm.runInContext(script("hora"), contexto);
    vm.runInContext(readFileSync("web/js/avisar-cliente.js", "utf8"), contexto);
    const cita = {token, cliente_telefono: "2281112233", hora_inicio: "10:00"};
    const mensaje = () => new URL(nodos["avi-enlace"].href).searchParams.get("text");
    await contexto.ofrecerAvisoCliente("movida", cita, {hora: "12:00"});
    assert.match(mensaje(), /12:00/);
    assert.ok(mensaje().endsWith("https://citas.sancodex.com/salon#t=" + token));

    await contexto.ofrecerAvisoCliente("cancelada", cita);
    assert.ok(mensaje().endsWith("https://citas.sancodex.com/salon"));
    assert.ok(!mensaje().includes(token));

    await contexto.ofrecerAvisoCliente("movida", {...cita, token: null}, {hora: "12:00"});
    assert.doesNotMatch(mensaje(), /#t=/);
});

test("M07: el alta no acepta ni copia la contraseña inicial", () => {
    const html = readFileSync("web/admin.html", "utf8");
    assert.doesNotMatch(html, /alta-password/);
    const alta = script("admin").split("async function guardarAlta")[1].split("function cerrarListo")[0];
    assert.doesNotMatch(alta, /alta-password|datos.password/);
    assert.match(script("admin"), /activar\.html#invitacion=/);
});

test("B03 · Las direcciones inválidas no se convierten en el nombre de otro negocio", async () => {
    const casos = JSON.parse(readFileSync("tests/fixtures/direcciones.json", "utf8"));
    const { onRequest, RESERVADOS } = await import("../functions/[slug].js");
    for (const [entrada, esperado] of Object.entries(casos)) {
        const url = "https://citas.sancodex.com/" + entrada;
        assert.equal(pagina(url)._leerUrl().slug, esperado, entrada);
        assert.equal(pagina("http://localhost/cita.html?n=" + entrada)._leerUrl().slug, esperado, entrada);
        const ctx = { request: new Request(url), params: { slug: entrada }, next: () => new Response("archivo"),
            env: { ASSETS: { fetch: async () => new Response("reservas") } } };
        const r = await onRequest(ctx);
        if (esperado) assert.equal(await r.text(), "reservas");
        else if (!RESERVADOS.includes(entrada.toLowerCase()) && !entrada.includes(".")) assert.equal(r.status, 404);
    }
});
