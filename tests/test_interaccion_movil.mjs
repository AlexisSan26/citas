import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const codigo = nombre => readFileSync(`web/js/${nombre}.js`, "utf8");

test("el teclado ajusta el área visible y mantiene el campo activo a la vista", () => {
    const estilos = new Map();
    const eventos = new Map();
    const area = {
        height: 640, offsetTop: 0, scale: 1,
        addEventListener: (nombre, fn) => eventos.set(nombre, fn),
    };
    const cola = [];
    let desplazamientos = 0;
    const campo = {
        matches: () => true,
        getBoundingClientRect: () => ({ top: 350, bottom: 398 }),
        scrollIntoView: () => { desplazamientos++; },
    };
    const window = {
        visualViewport: area,
        matchMedia: () => ({ matches: true, addEventListener() {} }),
        requestAnimationFrame: cb => cola.push(cb),
    };
    const document = { activeElement: campo, documentElement: { style: {
        setProperty: (clave, valor) => estilos.set(clave, valor),
        removeProperty: clave => estilos.delete(clave),
    } } };
    vm.runInNewContext(codigo("viewport-movil"), { window, document });
    cola.shift()();
    assert.equal(estilos.get("--alto-visible-movil"), "640px");
    assert.equal(desplazamientos, 0);

    Object.assign(area, { height: 320, offsetTop: 20 });
    eventos.get("resize")();
    eventos.get("scroll")();
    assert.equal(cola.length, 1);
    cola.shift()();
    assert.equal(estilos.get("--alto-visible-movil"), "320px");
    assert.equal(estilos.get("--desplazamiento-visible-movil"), "20px");
    assert.equal(desplazamientos, 1);

    area.scale = 1.5;
    eventos.get("resize")();
    cola.shift()();
    assert.equal(estilos.size, 0);
    assert.equal(desplazamientos, 1);
});

test("sin VisualViewport queda disponible el ajuste por CSS", () => {
    assert.doesNotThrow(() => vm.runInNewContext(codigo("viewport-movil"), { window: {} }));
});

test("las flechas recorren la tira de fechas y se deshabilitan en sus extremos", () => {
    const anterior = {};
    const siguiente = {};
    const pasos = [];
    const tira = {
        clientWidth: 200, scrollLeft: 0, scrollWidth: 650,
        querySelector: () => ({ offsetWidth: 60 }),
        scrollBy: valor => pasos.push(valor),
    };
    const contexto = vm.createContext({
        window: { location: { hostname: "localhost" }, addEventListener() {}, matchMedia: () => ({ matches: true }) },
        document: {
            addEventListener() {},
            getElementById: () => tira,
            querySelector: selector => selector.includes('"-1"') ? anterior : siguiente,
        },
    });
    vm.runInContext(codigo("cita"), contexto);
    contexto.actualizarFlechasFechas("tira-dias");
    assert.equal(anterior.disabled, true);
    assert.equal(siguiente.disabled, false);
    contexto.desplazarFechas("tira-dias", 1);
    assert.deepEqual({ ...pasos[0] }, { left: 140, behavior: "instant" });
    tira.scrollLeft = 450;
    contexto.actualizarFlechasFechas("tira-dias");
    assert.equal(anterior.disabled, false);
    assert.equal(siguiente.disabled, true);
    contexto.desplazarFechas("rep-tira-dias", -1);
    assert.equal(pasos[1].left, -140);
});
