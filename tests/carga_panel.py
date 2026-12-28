"""Prueba manual en MySQL desechable. Ejecutar pytest -s tests/carga_panel.py en Linux."""
import asyncio
import resource
import time
from statistics import quantiles

import httpx
import pytest


@pytest.mark.parametrize("paneles", [20, 100, 500])
def test_perfil(app, paneles, negocio, dueno, fecha_futura, caplog):
    import database
    caplog.set_level("INFO", logger="database")
    latencias = []
    fallos = []
    ruta = (f"/panel/horas_libres?fecha={fecha_futura}&servicio_id={negocio['corte']}"
            f"&prestador_id={negocio['luis']}")

    async def lecturas(cliente, posicion):
        # Una ronda de paneles abiertos juntos, distribuida entre los segundos 5 y 45.
        await asyncio.sleep(posicion * 40 / paneles)
        inicio = time.monotonic()
        respuestas = await asyncio.gather(cliente.get("/panel/agenda?fecha=" + fecha_futura), cliente.get(ruta))
        latencias.append((time.monotonic() - inicio) * 1000)
        fallos.extend(r.status_code for r in respuestas if r.status_code != 200)

    async def ejecutar():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local",
                                     headers=dueno["headers"]) as cliente:
            await asyncio.gather(*(lecturas(cliente, i) for i in range(paneles)))

    cpu, inicio = time.process_time(), time.monotonic()
    asyncio.run(ejecutar())
    duracion = time.monotonic() - inicio
    esperas = [r.args[0] for r in caplog.records if r.msg.startswith("espera_pool_ms=")]
    print(dict(paneles=paneles, pool=database.db_pool.pool_size, fallos=len(fallos), esperas=len(esperas),
               espera_max_ms=round(max(esperas, default=0)), p95_ms=round(quantiles(latencias, n=100)[94]),
               cpu_pct=round(100 * (time.process_time()-cpu) / duracion, 1),
               rss_max_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)))
    assert not fallos
