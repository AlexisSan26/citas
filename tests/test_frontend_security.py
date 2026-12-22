from pathlib import Path
import re


def test_cita_html_no_tiene_manejadores_inline_y_declara_acciones_delegadas():
    raiz = Path(__file__).resolve().parents[1]
    html = (raiz / "web" / "cita.html").read_text(encoding="utf-8")
    js = (raiz / "web" / "js" / "cita-eventos.js").read_text(encoding="utf-8")

    assert not re.search(r"\\son[a-z]+\\s*=", html, flags=re.IGNORECASE)
    acciones_html = set(re.findall(r'data-accion="([^"]+)"', html))
    acciones_js = set(re.findall(r'^    "([^"]+)":\\s*\\(\\) =>', js, flags=re.MULTILINE))

    assert acciones_html == {
        "reintentar",
        "mis-citas",
        "confirmar",
        "volver-agendar",
        "copiar-enlace",
        "agendar-otra",
        "abrir-reprogramar",
        "cancelar-cita",
        "confirmar-reprogramar",
    }
    assert acciones_html <= acciones_js
