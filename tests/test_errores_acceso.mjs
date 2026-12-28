import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function entorno() {
    const nodos = {};
    const campo = id => nodos[id] ??= {value:"prueba", classList: {remove() {}}};
    const ctx = vm.createContext({
        API_URL: "https://api.example", AbortController, setTimeout, clearTimeout,
        document: {getElementById: campo, addEventListener() {}}, window: {addEventListener() {}}
    });
    for (const script of ["peticion","auth"]) vm.runInContext(readFileSync("web/js/" + script + ".js", "utf8"), ctx);
    return {ctx, campo};
}

test("M07 distingue credenciales, plan, límite, servicio, desconexión y demora del login", async () => {
    for (const [estado, texto] of [[401,/correo o contraseña/i],[402,/plan/i],[429,/intentos/i],[503,/servicio/i],
        [500,/servicio/i],[0,/conexión/],[-1,/tardó demasiado/]]) {
        const {ctx, campo} = entorno();
        let envios = 0;
        ctx.originalFetch = async (url, {signal}) => {
            envios++;
            if (!estado) throw new TypeError();
            if (estado < 0) return { ok:true, json: () => new Promise((_,fallo) =>
                signal.addEventListener("abort", () => fallo(signal.reason))) };
            return new Response("{}", {status:estado, headers: {"Retry-After":"23"}});
        };
        if (estado < 0) ctx.setTimeout = fn => setTimeout(fn, 5);
        const entrar = () => ctx.iniciarSesion({preventDefault() {}});
        await entrar();
        assert.match(campo("login-msg").textContent, texto);
        assert.equal(campo("btn-login").disabled, false);
        if ([429,503].includes(estado)) {
            assert.match(campo("login-msg").textContent, /23 segundos/);
            await entrar();
            assert.equal(envios,1);
        }
    }
});

test("M07 el arranque conserva el error del servicio y no reenvía una escritura incierta", async () => {
    const {ctx,campo} = entorno();
    let envios = 0;
    for (const estado of [0, 503]) {
        const enviar = async () => {
            envios++;
            if (!estado) throw Error("network");
            return new Response("", {status:estado, headers:{"Retry-After":"4"}});
        };
        await assert.rejects(ctx.peticionJSON("/panel/citas", {method:"POST"}, enviar), e => {
            assert.equal(e.incierto,true);
            assert.match(e.message,/Comprueba el resultado/);
            ctx.mostrarErrorArranque(e);
            assert.doesNotMatch(campo("error-msg").textContent,/despertando|contraseña/i);
            return true;
        });
    }
    assert.equal(envios,2);
    assert.ok(ctx.segundosDeEspera(new Date(Date.now()+45000).toUTCString()) >= 43);
});
