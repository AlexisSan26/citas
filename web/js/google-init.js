// Google puede terminar de cargar antes o después de que /yo decida mostrar el login.
let botonGoogleListo = false;
function prepararBotonGoogle() {
    if (botonGoogleListo || !window.google?.accounts?.id || document.getElementById("pantalla-login").classList.contains("oculto")) return;
    iniciarGoogle();
    botonGoogleListo = true;
}
window.addEventListener("load", prepararBotonGoogle);
