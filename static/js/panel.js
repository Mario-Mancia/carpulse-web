/* Comportamientos de los paneles: copiar al portapapeles. */
(function () {
    "use strict";

    function copiar(texto) {
        if (navigator.clipboard && window.isSecureContext) { return navigator.clipboard.writeText(texto); }
        return new Promise(function (resolver, rechazar) {
            var area = document.createElement("textarea");
            area.value = texto;
            area.setAttribute("readonly", "");
            area.style.position = "fixed";
            area.style.opacity = "0";
            document.body.appendChild(area);
            area.select();
            try { document.execCommand("copy") ? resolver() : rechazar(); } catch (error) { rechazar(error); }
            document.body.removeChild(area);
        });
    }

    document.addEventListener("click", function (evento) {
        var boton = evento.target.closest("[data-copiar]");
        if (!boton) { return; }
        var origen = document.querySelector(boton.getAttribute("data-copiar"));
        if (!origen) { return; }
        var etiqueta = boton.querySelector(".etiqueta-copiar");
        var original = etiqueta ? etiqueta.textContent : "";
        copiar(origen.textContent.trim()).then(function () {
            if (etiqueta) { etiqueta.textContent = "Copiado"; }
        }, function () {
            if (etiqueta) { etiqueta.textContent = "No se pudo copiar"; }
        }).then(function () {
            window.setTimeout(function () { if (etiqueta) { etiqueta.textContent = original; } }, 1800);
        });
    });
})();
