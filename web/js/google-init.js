// Google Identity Services carga de forma asíncrona y debe estar listo antes de inicializar el botón.
window.addEventListener("load", function () {
    if (window.google && google.accounts && google.accounts.id) iniciarGoogle();
});
