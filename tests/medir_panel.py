"""B10. Panel sin sesión, solo recursos locales. Ejecutar desde la raíz del repo."""
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
import os
from pathlib import Path
from statistics import median
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WEB = Path("web").resolve()


class Recursos(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        ruta = (WEB / urlsplit(self.path).path.lstrip("/")).resolve()
        if not ruta.is_relative_to(WEB) or not ruta.is_file():
            return self.send_error(404)
        datos = gzip.compress(ruta.read_bytes(), mtime=0)
        self.send_response(200)
        self.send_header("Content-Type", guess_type(ruta)[0] or "application/octet-stream")
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store" if ruta.suffix == ".html" else "max-age=3600")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(datos)


def medir(browser, url):
    with browser.new_context(viewport={"width": 360, "height": 800}, is_mobile=True,
                             has_touch=True, service_workers="block") as contexto:
        pagina = contexto.new_page()
        cdp = contexto.new_cdp_session(pagina)
        cdp.send("Network.enable")
        cdp.send("Network.emulateNetworkConditions", dict(offline=False, latency=80,
                 downloadThroughput=500000, uploadThroughput=125000))
        visitas = []
        for _ in range(2):
            pagina.goto(url)
            visitas.append(pagina.evaluate(r"""() => {
                const nav = performance.getEntriesByType('navigation')[0];
                const locales = performance.getEntriesByType('resource').filter(e =>
                    new URL(e.name).origin === location.origin && /\.(js|css)$/.test(new URL(e.name).pathname));
                const red = [nav, ...locales.filter(e => e.transferSize > 0)];
                return [red.length, red.reduce((s,e) => s + e.encodedBodySize, 0), nav.loadEventEnd];
            }"""))
        return visitas


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Recursos) as servidor, sync_playwright() as p:
        Thread(target=servidor.serve_forever, daemon=True).start()
        navegador = p.chromium.launch(executable_path=os.getenv("TEST_CHROMIUM_BIN"))
        origen = f"http://127.0.0.1:{servidor.server_port}/panel.html"
        visitas = [medir(navegador, origen) for _ in range(3)]
        print("Chromium", navegador.version, "· solicitudes, bytes gzip, ms hasta load")
        for tipo, muestras in zip(("fría", "caliente"), zip(*visitas)):
            print(tipo, [median(columna) for columna in zip(*muestras)])
        navegador.close()
        servidor.shutdown()
