import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const cargar = (nombre, contexto) =>
    vm.runInNewContext(readFileSync(`web/js/${nombre}.js`, "utf8"), contexto);

test("abrir WhatsApp es independiente de confirmar el envío", async () => {
    const lista = {};
    const boton = {};
    const llamadas = [];
    const cita = { id: 9, hora_inicio: "14:30", cliente_nombre: "Ana", servicio: "Corte", prestador: "Luis",
        whatsapp_url: "https://wa.me/522281112233", recordatorio_enviado: false };
    const contexto = {
        document: { getElementById: () => lista },
        hoyMX: () => "2031-04-03", sumarDias: fecha => fecha, fechaLarga: fecha => fecha,
        esc: String, _hora12Cita: hora => hora, mostrarToast() {},
        api: async (...args) => { llamadas.push(args); return [cita]; },
    };
    lista.setAttribute = () => {};
    cargar("recordatorios", contexto);
    await contexto.cargarRecordatorios(0);
    assert.match(lista.innerHTML, /<a [^>]*target="_blank"[^>]*>/);
    const enlace = lista.innerHTML.match(/<a [\s\S]*?<\/a>/)[0];
    assert.doesNotMatch(enlace, /recordatorio-marcar-enviado/);
    assert.match(lista.innerHTML, /<button [^>]*recordatorio-marcar-enviado/);
    assert.equal(llamadas.length, 1);
    assert.match(contexto._htmlRecordatorios("2031-04-03", [{...cita, recordatorio_enviado:true}]), /Marcado manualmente/);
    await contexto.marcarEnviado(9, boton);
    assert.deepEqual(llamadas[1].slice(0, 2), ["/panel/recordatorios/9/enviado", "PUT"]);
    assert.deepEqual({...llamadas[1][2]}, {fecha: "2031-04-03", hora: "14:30"});
});

test("la agenda avisa solo de la cita activa más próxima en los siguientes 15 minutos", () => {
    const contexto = { document: { addEventListener() {} }, navigator: {}, setInterval() {}, setTimeout() {} };
    cargar("agenda", contexto);
    const fn = contexto.proximaCitaPorAvisar;
    const hoy = "2031-04-03";
    const citas = [
        {id: 1, estado: "activa", hora_inicio: "13:15"},
        {id: 2, estado: "activa", hora_inicio: "13:00"},
        {id: 3, estado: "cancelada", hora_inicio: "13:03"},
        {id: 4, estado: "activa", hora_inicio: "13:12"},
    ];
    const salto = {estado: "activa", hora_inicio: "03:00", inicio_utc: Date.now() / 1000 + 600};
    assert.equal(fn([salto], hoy, hoy, "01:50"), salto);
    assert.equal(fn([{...salto, revisar_zona: true}], hoy, hoy, "01:50"), null);
    assert.equal(fn(citas, hoy, hoy, "13:00").id, 4);
    assert.equal(fn([citas[0]], hoy, hoy, "13:00").id, 1);
    assert.equal(fn(citas, hoy, hoy, "12:44"), null);
    assert.equal(fn(citas, "2031-04-04", hoy, "13:00"), null);
});
