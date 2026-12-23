import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const codigo = readFileSync("web/js/mis-citas.js", "utf8");
const token = "a".repeat(32);
const ayer = () => {
    const d = new Date(new Date().toLocaleDateString("en-US", { timeZone: "America/Mexico_City" }));
    d.setDate(d.getDate() - 1);
    return d.toLocaleDateString("en-CA");
};
const hoy = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/Mexico_City" });

function entorno({ guardadas = [token], respuestas = [], errores = [] } = {}) {
    const almacenamiento = new Map([[`mis_citas_salon`, JSON.stringify(guardadas)]]);
    const boton = { classList: { toggle(_clase, oculto) { this.oculto = oculto; } } };
    const nodos = { "btn-mis-citas": boton, "mis-citas-lista": { innerHTML: "" } };
    let indice = 0;
    const contexto = vm.createContext({
        Date, Promise, JSON, Array, String, RegExp,
        localStorage: {
            getItem: clave => almacenamiento.get(clave) ?? null,
            setItem: (clave, valor) => almacenamiento.set(clave, valor),
        },
        tokenCitaValido: t => typeof t === "string" && /^[0-9a-f]{32}$/.test(t),
        $: id => nodos[id],
        _slug: "salon",
        _mayuscula: x => x,
        fechaLarga: x => x,
        hora12: x => x,
        esc: x => String(x),
        enlaceMiCita: (_slug, t) => `/salon#t=${t}`,
        mostrarVista() {},
        apiPublica: async () => {
            const i = indice++;
            if (errores[i]) throw new Error(errores[i]);
            return respuestas[i];
        },
    });
    vm.runInContext(codigo, contexto);
    return { contexto, almacenamiento, boton, nodos, tokens: () => JSON.parse(almacenamiento.get("mis_citas_salon")) };
}

const cita = (estado, fecha = hoy(), t = token) => ({
    token: t, estado, fecha, hora_inicio: "10:00", servicio: "Corte", prestador: "Ana",
});

test("una cita cancelada de hoy permanece y aparece como Cancelada", async () => {
    const e = entorno({ respuestas: [cita("cancelada")] });
    const lista = await e.contexto.sincronizarMisCitas();
    assert.equal(lista[0].estado, "cancelada");
    assert.deepEqual(e.tokens(), [token]);
    await e.contexto.abrirMisCitas();
    assert.match(e.nodos["mis-citas-lista"].innerHTML, /Cancelada/);
    assert.equal(e.boton.classList.oculto, false);
});

test("una cita de un día anterior se elimina del almacenamiento y oculta el botón", async () => {
    const e = entorno({ respuestas: [cita("cancelada", ayer())] });
    await e.contexto.sincronizarMisCitas();
    assert.deepEqual(e.tokens(), []);
    assert.equal(e.boton.classList.oculto, true);
});

test("los tokens del formato anterior de 32 caracteres hexadecimales siguen funcionando", async () => {
    const e = entorno({ guardadas: [token], respuestas: [cita("activa")] });
    const lista = await e.contexto.sincronizarMisCitas();
    assert.equal(lista.length, 1);
    assert.equal(lista[0].token, token);
    assert.deepEqual(e.tokens(), [token]);
});

test("GET refresca la fecha tras una reprogramación antes de decidir si conserva el token", async () => {
    const e = entorno({ respuestas: [cita("activa", hoy())] });
    const lista = await e.contexto.sincronizarMisCitas();
    assert.equal(lista[0].fecha, hoy());
    assert.deepEqual(e.tokens(), [token]);
});

test("un error de red conserva el token y mantiene visible el botón", async () => {
    const e = entorno({ errores: ["Sin conexión con el servidor. Revisa tu internet."] });
    const lista = await e.contexto.sincronizarMisCitas();
    assert.equal(lista[0].error, true);
    assert.deepEqual(e.tokens(), [token]);
    assert.equal(e.boton.classList.oculto, false);
});

test("solo Cita activa cambia a Cita confirmada en el detalle", () => {
    const detalle = readFileSync("web/js/cita-mi-cita.js", "utf8");
    assert.match(detalle, /activa: "Cita confirmada"/);
    assert.match(detalle, /cancelada: "Cita cancelada"/);
    assert.match(detalle, /no_llego: "No asististe"/);
    assert.match(detalle, /completada: "Cita completada"/);
});
