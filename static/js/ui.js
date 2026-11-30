/* Comportamientos generales de la interfaz. */
(function () {
    "use strict";

    function iniciarTooltips() {
        if (!window.bootstrap) { return; }
        document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {
            window.bootstrap.Tooltip.getOrCreateInstance(el);
        });
    }

    /* Índice lateral con la sección visible resaltada (manual de uso). */
    function iniciarIndice() {
        var enlaces = document.querySelectorAll("[data-indice] a[href^='#']");
        if (!enlaces.length || !("IntersectionObserver" in window)) { return; }
        var ids = [];
        var mapa = {};
        enlaces.forEach(function (enlace) {
            var id = enlace.getAttribute("href").slice(1);
            var seccion = document.getElementById(id);
            if (seccion) { ids.push(id); mapa[id] = { enlace: enlace, seccion: seccion }; }
        });
        var visibles = {};
        var observador = new IntersectionObserver(function (entradas) {
            entradas.forEach(function (entrada) { visibles[entrada.target.id] = entrada.isIntersecting; });
            var primero = ids.find(function (id) { return visibles[id]; });
            if (!primero) { return; }
            ids.forEach(function (id) {
                var activo = id === primero;
                mapa[id].enlace.classList.toggle("activo", activo);
                if (activo) { mapa[id].enlace.setAttribute("aria-current", "true"); }
                else { mapa[id].enlace.removeAttribute("aria-current"); }
            });
        }, { rootMargin: "-90px 0px -60% 0px" });
        ids.forEach(function (id) { observador.observe(mapa[id].seccion); });
    }

    document.addEventListener("DOMContentLoaded", function () {
        iniciarTooltips();
        iniciarIndice();
    });
})();
