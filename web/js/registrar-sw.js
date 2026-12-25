// Registro de la PWA desde un archivo externo para permitir CSP sin scripts inline.
if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
}
