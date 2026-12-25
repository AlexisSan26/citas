import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function interfaz() {
    const nodos = {};
    const atributos = new Map();
    const progreso = ["servicio", "prestador", "dia", "hora", "datos"].map(paso => ({
        dataset: { pasoReserva: paso },
        setAttribute(nombre, valor) { atributos.set(paso + nombre, valor); },
        removeAttribute(nombre) { atributos.delete(paso + nombre); },
        classList: { toggle() {} },
    }));
    const contexto = vm.createContext({
        window: { location: new URL("http://localhost:5500/cita.html?n=salon"), addEventListener() {} },
        document: {
            addEventListener() {},
            getElementById: id => nodos[id] ??= { classList: { toggle() {} }, innerHTML: "" },
            querySelectorAll: () => progreso,
        },
    });
    vm.runInContext(readFileSync("web/js/hora.js", "utf8"), contexto);
    vm.runInContext(readFileSync("web/js/cita.js", "utf8"), contexto);
    return { contexto, atributos, nodos, correr: codigo => vm.runInContext(codigo, contexto) };
}

test("el resumen usa la cotización vigente y escapa nombres", () => {
    const { correr, nodos, atributos } = interfaz();
    correr(`_negocio = { servicios: [{ id: 1, nombre: "Corte",
        variantes: [{ id: 2, nombre: "Corte <largo>" }],
        extras: [{ id: 9, nombre: "Peinado & lavado" }] }], prestadores: [{ id: 4, nombre: "Ana" }] };
        Object.assign(_sel, { servicio: 2, servicioRaiz: 1, prestador: 4, extrasIds: [9], precioTotal: 165,
            duracionTotal: 45, fecha: "2030-03-03", hora: "10:00" });
        actualizarResumenReserva("datos");`);
    const html = nodos["reserva-seleccion"].innerHTML;
    assert.match(html, /Corte &lt;largo&gt;/);
    assert.match(html, /Peinado &amp; lavado/);
    assert.match(html, /<dd>\$165<\/dd>/);
    assert.match(html, /45 min/);
    assert.equal(atributos.get("datosaria-current"), "step");
    correr('_sel.precioTotal = null; _sel.duracionTotal = null; _sel.hora = null; actualizarResumenReserva("hora");');
    assert.doesNotMatch(nodos["reserva-seleccion"].innerHTML, /165|45 min/);
    assert.equal(atributos.get("horaaria-current"), "step");
    assert.equal(atributos.has("datosaria-current"), false);
});

test("las horas ocupadas siguen deshabilitadas y las libres se pueden elegir", () => {
    const { contexto } = interfaz();
    const html = contexto._htmlHoras({ horas: ["10:30"], ocupadas: ["10:00"] }, "elegirHora");
    assert.match(html, /class="hora ocupada" disabled/);
    assert.match(html, /data-accion="elegirHora" data-hora="10:30"/);
    assert.match(html, /leyenda-horas/);
});

test("el texto del botón cambia con el brillo del color del negocio", () => {
    const { contexto } = interfaz();
    assert.equal(contexto._textoSobre("#ffffff"), "#000000");
    assert.equal(contexto._textoSobre("#000000"), "#ffffff");
    assert.equal(contexto._textoSobre("#736d70"), "#ffffff");
    assert.equal(contexto._textoSobre("#7a7578"), "#000000");
});

test("B04: Mi cita usa la referencia del profesional, incluso tras un cambio de nombre", () => {
    const { correr } = interfaz();
    correr(`_negocio = {prestadores: [
        {id: 1, nombre: "Luis", dias: [0]}, {id: 2, nombre: "Luis", dias: [1]}
    ]};
    let _cita = {prestador: "Luis", prestador_id: 2};
    _sel.prestador = 1;`);
    assert.deepEqual([...correr('_diasQueTrabaja("tira-dias")')], [0]);
    assert.deepEqual([...correr('_diasQueTrabaja("rep-tira-dias")')], [1]);
    correr('_cita.prestador = "Nombre anterior"');
    assert.deepEqual([...correr('_diasQueTrabaja("rep-tira-dias")')], [1]);
    correr('_cita = {prestador: "Luis"}');
    assert.equal(correr('_diasQueTrabaja("rep-tira-dias")'), null);
    correr('_cita.prestador_id = 3');
    assert.equal(correr('_diasQueTrabaja("rep-tira-dias")'), null);
});
