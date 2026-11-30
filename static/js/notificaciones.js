/* Campana de notificaciones: el menú se pide solo al abrirlo y el contador se refresca de forma ligera. */
(function () {
    "use strict";

    var campana = document.getElementById("campana-notificaciones");
    if (!campana) { return; }

    var contador = campana.querySelector("[data-campana-contador]");
    var boton = campana.querySelector(".campana-boton");
    var contenido = campana.querySelector("[data-campana-contenido]");
    var CADA_MS = 90000;
    var pidiendo = false;

    function pintar(total) {
        if (!contador) { return; }
        contador.textContent = total > 99 ? "99+" : String(total);
        if (total > 0) { contador.removeAttribute("hidden"); } else { contador.setAttribute("hidden", ""); }
        if (boton) {
            boton.setAttribute("aria-label", total > 0 ? "Notificaciones: " + total + " sin leer" : "Notificaciones");
        }
    }

    function refrescarContador() {
        if (document.hidden) { return; }
        fetch(campana.getAttribute("data-url-contador"), { credentials: "same-origin", headers: { "Accept": "application/json" } })
            .then(function (respuesta) { return respuesta.ok ? respuesta.json() : null; })
            .then(function (datos) { if (datos && typeof datos.no_leidas === "number") { pintar(datos.no_leidas); } })
            .catch(function () { /* sin red: se reintenta en el siguiente ciclo */ });
    }

    function cargarMenu() {
        if (pidiendo || !contenido) { return; }
        pidiendo = true;
        fetch(campana.getAttribute("data-url-recientes"), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
            .then(function (respuesta) {
                if (!respuesta.ok) { throw new Error("estado " + respuesta.status); }
                return respuesta.text();
            })
            .then(function (html) {
                contenido.innerHTML = html;
                var marca = contenido.querySelector("[data-total-sin-leer]");
                if (marca) { pintar(Number(marca.getAttribute("data-total-sin-leer")) || 0); }
            })
            .catch(function () {
                contenido.innerHTML = '<p class="campana-cargando text-body-secondary mb-0">No se pudieron cargar. Intenta de nuevo.</p>';
            })
            .then(function () { pidiendo = false; });
    }

    campana.addEventListener("show.bs.dropdown", cargarMenu);
    window.setInterval(refrescarContador, CADA_MS);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) { refrescarContador(); } });
})();
