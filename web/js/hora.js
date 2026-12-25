// 24:00 designa el fin del día de la cita. 00:00 es el inicio del mismo día.
function hora12(hhmm, conPuntos = false) {
    if (!hhmm) return "--";
    const [h, m] = hhmm.split(":").map(Number);
    if (h === 24 && m === 0) return "medianoche del día siguiente";
    const periodo = h < 12 ? "am" : "pm";
    return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${conPuntos ? periodo[0] + ".m." : periodo}`;
}
