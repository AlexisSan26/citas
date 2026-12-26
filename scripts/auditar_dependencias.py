"""CI. Mantener visibles los avisos y rechazar excepciones caducadas o sin justificar."""
import json
import subprocess
import sys
from datetime import datetime, timezone, date
from pathlib import Path


def revisar(informe, excepciones, hoy):
    for clave, datos in excepciones.items():
        if not datos["motivo"].strip() or date.fromisoformat(datos["vence"]) <= hoy:
            raise ValueError(f"Revisar excepción vencida o sin justificación: {clave}")
    pendientes = []
    for dep in informe["dependencies"]:
        if dep.get("skip_reason"):
            raise ValueError(f"No se auditó {dep['name']}")
        for aviso in dep["vulns"]:
            clave = f"{dep['name']}=={dep['version']} {aviso['id']}"
            if clave not in excepciones or aviso["fix_versions"]:
                pendientes.append(clave)
            else:
                print(f"Excepción temporal {clave} hasta {excepciones[clave]['vence']}")
    return pendientes


if __name__ == "__main__":
    excepciones = json.loads(Path("docs/excepciones-dependencias.json").read_text())
    proceso = subprocess.run([sys.executable, "-m", "pip_audit", "--strict", "--require-hashes",
                              "--disable-pip", "-r", "requirements-dev.txt", "-f", "json"],
                             stdout=subprocess.PIPE, text=True)
    if proceso.returncode not in (0, 1) or not proceso.stdout:
        raise SystemExit("No se completó pip-audit")
    informe = json.loads(proceso.stdout)
    if not informe["dependencies"] or (proceso.returncode and not any(d.get("vulns") for d in informe["dependencies"])):
        raise SystemExit("Resultado de auditoría incompleto")
    avisos = revisar(informe, excepciones, datetime.now(timezone.utc).date())
    for aviso in avisos:
        print(f"::error::Dependencia por revisar: {aviso}")
    sys.exit(bool(avisos))
