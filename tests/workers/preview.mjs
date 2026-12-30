import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { Miniflare, createFetchMock } from "miniflare";

test("Pages Functions evitan redirect error, incompatible con Workers", () => {
    function revisar(directorio) {
        for (const archivo of readdirSync(directorio, { withFileTypes: true })) {
            const ruta = directorio + "/" + archivo.name;
            if (archivo.isDirectory()) revisar(ruta);
            else if (ruta.endsWith(".js")) {
                assert.doesNotMatch(readFileSync(ruta, "utf8"), /redirect\s*:\s*["']error["']/,
                    ruta + " debe rechazar redirecciones mediante manual y response.ok");
            }
        }
    }
    revisar("functions");
});

for (const status of [200, 301, 302, 307, 308, 404, 503]) {
    test("workerd genera vista social e iconos solo con respuesta OK, HTTP " + status, async () => {
        const mock = createFetchMock();
        mock.disableNetConnect();
        const api = "https://sintetica.example";
        const payload = { nombre: "Salón Prueba", logo_url: "/publico/salon/imagen/logo?v=abc" };
        const endpoint = mock.get(api);
        endpoint.intercept({ path: "/publico/salon" }).reply(status, JSON.stringify(payload), {
            headers: { "Content-Type": "application/json", Location: "https://ajeno.example/datos" }
        }).times(2);
        const worker = new Miniflare({
            modules: true, modulesRules: [{ type: "ESModule", include: ["**/*.js"] }], scriptPath: "tests/workers/entry.js",
            compatibilityDate: "2026-07-30", fetchMock: mock,
            bindings: { PREVIEW_ORIGIN: "https://ensayo.pages.dev", API_URL: api }
        });
        try {
            const pagina = await worker.dispatchFetch("https://ensayo.pages.dev/salon", {
                headers: { "User-Agent": "WhatsApp/2.24" }
            });
            assert.equal(pagina.status, 200);
            assert.equal(pagina.headers.get("Strict-Transport-Security"), "max-age=300");
            assert.match(pagina.headers.get("Content-Security-Policy-Report-Only"), /script-src 'self'/);
            const html = await pagina.text();
            const respuesta = await worker.dispatchFetch("https://ensayo.pages.dev/salon/manifest.webmanifest");
            const manifest = await respuesta.json();
            if (status === 200) {
                assert.match(html, /property="og:image" content="https:\/\/sintetica.example\/publico\/salon\/imagen\/logo\?v=abc"/);
                assert.equal(manifest.name, payload.nombre);
                assert.deepEqual(manifest.icons.map(i => i.src), [
                    api + "/publico/salon/icono/192?v=abc&icono=2",
                    api + "/publico/salon/icono/512?v=abc&icono=2",
                    api + "/publico/salon/icono/512?v=abc&icono=2&maskable=true"
                ]);
            } else {
                assert.doesNotMatch(html, /og:image/);
                assert.deepEqual(manifest.icons, []);
            }
            mock.assertNoPendingInterceptors();
        } finally {
            await worker.dispose();
        }
    });
}
