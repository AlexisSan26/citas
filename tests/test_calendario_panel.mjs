import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function panel(archivos = ["calendario-panel"]) {
    const elementos = new Map();
    const elemento = id => {
        if (!elementos.has(id)) elementos.set(id, {value: "", textContent: "", innerHTML: "", replaceChildren() { this.innerHTML = ""; } });
        return elementos.get(id);
    };
    const contexto = vm.createContext({
        document: {getElementById: elemento, addEventListener() {}},
        URLSearchParams, sesionCachePanel: {}, navigator: {}, setInterval() {}, setTimeout() {},
        hoyMX: () => "2032-02-10", fechaLarga: fecha => fecha,
        sumarDias: (fecha, n) => new Date(Date.parse(fecha) + n * 864e5).toISOString().slice(0, 10),
        esc: String, _hora12Cita: hora => hora,
    });
    for (const nombre of ["zonas", ...archivos]) vm.runInContext(readFileSync(`web/js/${nombre}.js`, "utf8"), contexto);
    return { contexto, elemento };
}

test("calendario: febrero bisiesto, fechas seleccionadas y cambio de año", () => {
    const { contexto, elemento } = panel();
    contexto.pintarCalendarioAgenda("2032-02-10");
    const html = elemento("agenda-dias").innerHTML;
    assert.equal((html.match(/<button/g) || []).length, 29);
    assert.match(html, /2032-02-10" aria-pressed="true" aria-current="date"/);
    assert.equal(contexto._inicioMesAgenda("2032-01-06", -1), "2031-12-01");
    assert.equal(contexto._inicioMesAgenda("2032-12-31", 1), "2033-01-01");
});

test("calendario: distingue disponibilidad nueva de una respuesta tardía y abre la selección correcta", async () => {
    const { contexto, elemento } = panel();
    const pendientes = [];
    contexto.api = ruta => new Promise(resolve => pendientes.push({ruta, resolve}));
    let fecha = "2032-02-10";
    contexto._fechaAgenda = () => fecha;
    elemento("agenda-servicio-libre").value = "2";
    elemento("agenda-persona-libre").value = "4";
    const anterior = contexto.cargarHorasLibresAgenda();
    fecha = "2032-02-11";
    const actual = contexto.cargarHorasLibresAgenda();
    assert.match(pendientes[1].ruta, /fecha=2032-02-11&servicio_id=2&prestador_id=4/);
    pendientes[1].resolve({ horas: ["10:00"] });
    await actual;
    pendientes[0].resolve({ horas: ["12:00"] });
    await anterior;
    assert.match(elemento("agenda-horas-libres").innerHTML, /10:00/);
    assert.doesNotMatch(elemento("agenda-horas-libres").innerHTML, /12:00/);
    contexto.abrirNuevaCita = datos => assert.deepEqual({...datos}, {
        servicio: 2, prestador: 4, fecha: "2032-02-11", hora: "10:00",
    });
    contexto.reservarHoraAgenda("10:00");
});

test("agenda: muestra próximas antes de pendientes e historial plegado", () => {
    const { contexto } = panel(["agenda"]);
    const cita = { hora_inicio: "10:00", hora_fin: "10:30", servicio: "Corte", prestador: "Luis",
        cliente_telefono: "", precio: 100, estado: "activa" };
    const html = contexto._htmlAgenda("2032-02-11", [
        { ...cita, id: 1, cliente_nombre: "Cancelada", estado: "cancelada", hora_inicio: "09:00" },
        { ...cita, id: 2, cliente_nombre: "Próxima Ana" },
    ]);
    assert.ok(html.indexOf("Próxima Ana") < html.indexOf("Historial del día"));
    assert.match(html, /<details class="agenda-historial">/);
    const ayer = contexto._htmlAgenda("2032-02-09", [{ ...cita, id: 3, cliente_nombre: "Ayer" }]);
    assert.match(ayer, /Pendientes de cierre/);
    assert.match(ayer, /chip-pendiente/);
    assert.doesNotMatch(ayer, /Próxima cita/);
});

test("M15 distribuye el sondeo entre 5 y 45 segundos por panel", () => {
    const intervalos = [0, 0.5, 0.99].map(azar => {
        const entorno = {document: {addEventListener() {}}, navigator: {},
            Math: {random: () => azar}, setTimeout(fn, ms) { entorno.ms = ms; }};
        vm.runInNewContext(readFileSync("web/js/agenda.js", "utf8"), entorno);
        return entorno.ms;
    });
    assert.deepEqual(intervalos, [5000, 25000, 44600]);
});
