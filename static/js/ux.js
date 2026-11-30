/* Texto grande y exportar a PDF (Fase 9.5). El texto grande se recuerda en este navegador. */
(function () {
    "use strict";

    var CLAVE = "texto";

    function esGrande() {
        return document.documentElement.getAttribute("data-texto") === "grande";
    }

    function aplicar(grande, guardar) {
        if (grande) {
            document.documentElement.setAttribute("data-texto", "grande");
        } else {
            document.documentElement.removeAttribute("data-texto");
        }
        if (guardar) {
            try { localStorage.setItem(CLAVE, grande ? "grande" : "normal"); } catch (error) { /* almacenamiento no disponible */ }
        }
        document.querySelectorAll("[data-alternar-texto]").forEach(function (boton) {
            boton.setAttribute("aria-pressed", grande ? "true" : "false");
            boton.setAttribute("aria-label", grande ? "Volver al tamaño de texto normal" : "Agrandar el texto");
            boton.setAttribute("title", grande ? "Texto normal" : "Texto grande");
        });
        document.querySelectorAll("[data-interruptor-texto]").forEach(function (interruptor) {
            interruptor.checked = grande;
        });
        if (guardar) {
            document.dispatchEvent(new CustomEvent("texto:cambio", { detail: { grande: grande } }));
        }
    }

    document.addEventListener("DOMContentLoaded", function () {
        aplicar(esGrande(), false);
        document.querySelectorAll("[data-alternar-texto]").forEach(function (boton) {
            boton.addEventListener("click", function () { aplicar(!esGrande(), true); });
        });
        document.querySelectorAll("[data-interruptor-texto]").forEach(function (interruptor) {
            interruptor.addEventListener("change", function () { aplicar(interruptor.checked, true); });
        });
        document.querySelectorAll("[data-imprimir]").forEach(function (boton) {
            boton.addEventListener("click", function () { window.print(); });
        });
    });
})();
