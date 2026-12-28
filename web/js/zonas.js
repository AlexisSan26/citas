// Catálogo mexicano contrastado con zonas.py en las pruebas de contrato.
const ZONAS_MX = {
    "America/Mexico_City": "Centro · Ciudad de México, Veracruz y resto del centro",
    "America/Cancun": "Quintana Roo",
    "America/Hermosillo": "Sonora",
    "America/Mazatlan": "Pacífico · Sinaloa, Nayarit y Baja California Sur",
    "America/Bahia_Banderas": "Centro · Bahía de Banderas, Nayarit",
    "America/Merida": "Centro · Yucatán y Campeche",
    "America/Monterrey": "Centro · Monterrey y noreste sin horario estacional",
    "America/Chihuahua": "Centro · Chihuahua sin horario estacional",
    "America/Tijuana": "Baja California · Tijuana y Mexicali (estacional)",
    "America/Ciudad_Juarez": "Frontera · Ciudad Juárez y zona oeste (estacional)",
    "America/Ojinaga": "Frontera · Ojinaga y zona este de Chihuahua (estacional)",
    "America/Matamoros": "Frontera · Matamoros, Reynosa, Nuevo Laredo, Anáhuac, Acuña y Piedras Negras (estacional)"
};
const CENTRO_MX = "America/Mexico_City";

function llenarZonas(campo, seleccion = "") {
    campo.replaceChildren(new Option("Elige la zona del negocio", ""));
    for (const [clave, nombre] of Object.entries(ZONAS_MX)) {
        campo.add(new Option(nombre, clave));
    }
    campo.value = seleccion;
}

function zonaReloj(zona) {
    // Algunos motores anteriores no reconocen Ciudad Juárez por su nombre.
    if (zona === "America/Ciudad_Juarez") {
        try { new Intl.DateTimeFormat("es", { timeZone: zona }); }
        catch { return "America/Denver"; }
    }
    return zona || CENTRO_MX;
}

function zonaPanel() {
    return zonaReloj(sesionCachePanel?.zona);
}
