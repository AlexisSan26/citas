import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const script = nombre => readFileSync(`web/js/${nombre}.js`, "utf8");
function control(id) {
    return {
        dataset: { panelAction: "accion", id }, childNodes: ["Guardar"], disabled: false,
        replaceChildren(...nodos) { this.textContent = nodos.join(""); },
    };
}

test("un repintado no duplica la operación y un error libera el registro", async () => {
    const contexto = vm.createContext({});
    vm.runInContext(script("guardado"), contexto);
    const boton = control("7");
    const espera = Promise.withResolvers();
    const envio = contexto.guardarUnaVez(boton, () => espera.promise);
    await contexto.guardarUnaVez(control("7"), () => assert.fail("envío duplicado"));
    assert.equal(await contexto.guardarUnaVez(control("8"), () => 8), 8);
    espera.reject(new Error("sin conexión"));
    await assert.rejects(envio, /sin conexión/);
    assert.equal(boton.disabled, false);
    assert.equal(boton.textContent, "Guardar");
    assert.equal(await contexto.guardarUnaVez(boton, () => 7), 7);
});

for (const [archivo, funcion, conId] of [
    ["bloqueos", "crearBloqueo"], ["bloqueos", "quitarBloqueo", true],
    ["telefonos", "bloquearDesdeFormulario"], ["telefonos", "bloquearDesdeCita", true],
    ["telefonos", "desbloquearTelefono", true], ["prestadores", "alternarPrestador", true],
    ["servicios", "alternarServicio", true], ["cita-mi-cita", "cancelarMiCita"],
    ["admin", "cambiarActivo", true], ["admin", "renovarInvitacion", true], ["admin", "guardarVence"],
]) {
    test(`${funcion} · dos toques durante la escritura envían una sola petición`, async () => {
        const boton = control(conId ? "7" : undefined);
        const registro = { id: 7, activo: true, invitacion_pendiente: true, estado: "activa",
            telefono: "2281112233", cliente_telefono: "2281112233", cliente_nombre: "Ana" };
        const entorno = vm.createContext({
            registro, _citasAgenda: [registro], sesionCachePanel: {}, cachePanelVigente: () => true,
            document: { getElementById: () => ({ value: "7" }) },
            contextoDialogo: () => () => true, contextoCita: () => () => true, datosCitaDialogo: () => "Ana",
            pedirDecision: async () => true, registroActualPanel: async () => registro,
        });
        vm.runInContext(script("guardado") + "\n" + script(archivo), entorno);
        vm.runInContext({
            bloqueos: '_bloqueos = [registro]; _cuando = () => ""; _rangoBloqueo = () => ({ inicio: "10", fin: "11" });',
            telefonos: "_telefonosBloqueados = [registro];",
            servicios: "_servicios = [registro];",
            prestadores: "_prestadores = [registro];",
            "cita-mi-cita": 'let _slug = "local"; _cita = registro; _token = "prueba"; _yaEmpezo = () => false;',
            admin: "_negocios = [registro]; _actual = registro;",
        }[archivo], entorno);
        let envios = 0;
        const espera = Promise.withResolvers();
        const escribir = async () => { envios++; await espera.promise; throw new Error("Sin conexión"); };
        Object.assign(entorno, {
            api: escribir, apiPublica: escribir, escribirPanel: escribir, mostrarToast() {}, _mensajeCita() {},
            cargarServicios() {}, cargarPrestadores() {}, abrirTelefonos() {}, cargarBloqueos() {},
        });
        const ejecutar = () => conId ? entorno[funcion](7, boton) : entorno[funcion](boton);
        const ambos = Promise.all([ejecutar(), ejecutar()]);
        await new Promise(resolve => setImmediate(resolve));
        assert.equal(envios, 1);
        assert.equal(boton.disabled, true);
        assert.equal(boton.textContent, "Guardando…");
        espera.resolve();
        await ambos;
        assert.equal(boton.disabled, false);
        assert.equal(boton.textContent, "Guardar");
    });
}

test("la cancelación tardía solo quita el enlace enviado, incluso si ya se abrió otra cita", async () => {
    const quitadas = [];
    const espera = Promise.withResolvers();
    const entorno = vm.createContext({
        _slug: "norte", contextoDialogo: () => () => true, datosCitaDialogo: () => "", pedirDecision: async () => true,
        apiPublica: () => espera.promise, _quitarMiCita: (...args) => quitadas.push(args),
    });
    vm.runInContext(script("guardado") + "\n" + script("cita-mi-cita"), entorno);
    vm.runInContext('_token = "A"; _cita = {estado:"activa"}; _yaEmpezo = () => false;', entorno);
    const envio = entorno.cancelarMiCita(control());
    await new Promise(resolve => setImmediate(resolve));
    vm.runInContext('_token = "B"; _cita = {estado:"activa", cliente_nombre:"Ana"};', entorno);
    espera.resolve();
    await envio;
    assert.deepEqual(quitadas, [["norte", "A"]]);
    assert.equal(vm.runInContext('_cita.estado', entorno), "activa");
});
