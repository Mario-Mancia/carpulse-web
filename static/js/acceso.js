/* Pantallas de acceso: mostrar u ocultar la contraseña. */
(function () {
    "use strict";

    document.addEventListener("click", function (evento) {
        var boton = evento.target.closest("[data-ver-clave]");
        if (!boton) { return; }
        var grupo = boton.closest(".input-group");
        var campo = grupo ? grupo.querySelector("input") : null;
        if (!campo) { return; }
        var mostrar = campo.type === "password";
        campo.type = mostrar ? "text" : "password";
        boton.setAttribute("aria-pressed", mostrar ? "true" : "false");
        boton.setAttribute("aria-label", mostrar ? "Ocultar contraseña" : "Mostrar contraseña");
        var icono = boton.querySelector(".material-symbols-rounded");
        if (icono) { icono.textContent = mostrar ? "visibility_off" : "visibility"; }
    });
})();
