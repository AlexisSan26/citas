// El servidor determina las fechas del negocio. No convertirlas a la zona del dispositivo.
const fechaResumen = new Intl.DateTimeFormat("es-MX", {
    day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
});
const monedaResumen = new Intl.NumberFormat("es-MX", {
    style: "currency", currency: "MXN", trailingZeroDisplay: "stripIfInteger",
});
let solicitudResumen = 0;
let diaResumen;

function revisarDiaResumen() {
    if (document.body.dataset.pantalla !== "resumen" || document.hidden || !cachePanelVigente(sesionCachePanel)) return;
    if (diaResumen !== hoyMX()) {
        cargarResumen(document.querySelector('.resumen-periodos [aria-pressed="true"]').dataset.periodo);
    }
}
document.addEventListener("visibilitychange", revisarDiaResumen);
setInterval(revisarDiaResumen, 60000);

async function cargarResumen(periodo = "hoy") {
    const sesion = sesionCachePanel;
    diaResumen = hoyMX();
    const solicitud = ++solicitudResumen;
    const vigente = () => solicitud === solicitudResumen && cachePanelVigente(sesion)
        && document.body.dataset.pantalla === "resumen";
    const contenido = document.getElementById("resumen-contenido");
    document.querySelectorAll(".resumen-periodos button").forEach(b => {
        b.setAttribute("aria-pressed", String(b.dataset.periodo === periodo));
    });
    contenido.textContent = "Cargando resumen…";
    try {
        const datos = await api("/panel/resumen?periodo=" + periodo);
        if (vigente()) contenido.innerHTML = pintarResumen(datos);
    } catch {
        if (!vigente()) return;
        contenido.innerHTML = `<p>No se pudo cargar el resumen.</p>
            <button class="btn btn-outline-primary" data-panel-click="resumen-periodo"
                    data-periodo="${esc(periodo)}">Reintentar</button>`;
    }
}

function pintarResumen(datos) {
    const { desde, hasta, por_cobrar: pendientes, profesionales, mas_pedidos: pedidos } = datos;
    const fechas = fechaResumen.formatRange
        ? fechaResumen.formatRange(new Date(desde), new Date(hasta))
        : [...new Set([desde, hasta])].map(d => fechaResumen.format(new Date(d))).join(" – ");
    const equipo = datos.tipo === "barberia" ? "Por barbero" : "Por profesional";
    return `
        <p class="resumen-fecha">${esc(fechas)}</p>
        <div class="resumen-cifras">
            <div class="resumen-ventas">Citas completas<strong>${monedaResumen.format(datos.ventas)}</strong></div>
            <div>Servicios realizados<strong>${datos.servicios}</strong></div>
            ${pendientes ? `<div class="resumen-pendientes">
                <div>Por cobrar hoy<strong>${monedaResumen.format(pendientes.importe)}</strong></div>
                <span>${pendientes.cantidad} ${pendientes.cantidad === 1 ? "cita activa" : "citas activas"}</span>
            </div>` : ""}
            <div>Cancelaciones<strong>${datos.cancelaciones}</strong></div>
            <div>No llegaron<strong>${datos.no_llegaron}</strong></div>
        </div>
        <p class="resumen-nota">${pendientes ? "«Por cobrar hoy» estima el total de las citas activas. " : ""}Los importes incluyen extras. La agenda no registra pagos.</p>
        <div class="resumen-detalles">
            ${profesionales.length > 1 ? `<section>
                <h2>${equipo}</h2>
                <table>
                    <thead><tr><th>Nombre</th><th>Servicios</th><th>Ventas</th></tr></thead>
                    <tbody>${profesionales.map(p => `<tr>
                        <th scope="row">${esc(p.nombre)}</th><td>${p.servicios}</td><td>${monedaResumen.format(p.ventas)}</td>
                    </tr>`).join("")}</tbody>
                </table>
            </section>` : ""}
            <section>
                <h2>Servicios más pedidos</h2>
                ${pedidos.length ? `<ol>${pedidos.map(s => `<li>
                    <span>${esc(s.nombre)}</span><strong>${s.cantidad}</strong>
                </li>`).join("")}</ol>` : "Sin citas completadas en este periodo."}
            </section>
        </div>`;
}
