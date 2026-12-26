// Solo para el servidor estático de desarrollo. En Pages responde functions/entorno.js.js.
const API_URL = (() => {
    const h = location.hostname;
    if (h === "localhost" || h === "127.0.0.1") return "http://127.0.0.1:8000";
    if (/^(?:192\.168\.\d{1,3}|10\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3})\.\d{1,3}$/.test(h)) {
        return `http://${h}:8000`;
    }
    throw new Error("Entorno de Agenda Ya sin configurar");
})();
