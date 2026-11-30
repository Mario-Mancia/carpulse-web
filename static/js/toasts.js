/* Avisos emergentes (toasts). API global:  Toast.mostrar("success" | "error" | "warning" | "info", "Texto") */
(function (global) {
    "use strict";

    var TIPOS = {
        success: { icono: "check_circle", titulo: "Listo" },
        error: { icono: "error", titulo: "Error" },
        warning: { icono: "warning", titulo: "Atención" },
        info: { icono: "info", titulo: "Información" }
    };

    function contenedor() {
        var c = document.getElementById("contenedor-toasts");
        if (!c) {
            c = document.createElement("div");
            c.id = "contenedor-toasts";
            c.className = "toast-container position-fixed top-0 end-0 p-3";
            c.setAttribute("aria-live", "polite");
            c.setAttribute("aria-atomic", "true");
            document.body.appendChild(c);
        }
        return c;
    }

    function activar(elemento) {
        if (!global.bootstrap) { return; }
        global.bootstrap.Toast.getOrCreateInstance(elemento, { delay: 5000 }).show();
    }

    function crear(clase, texto, tipo) {
        var el = document.createElement(tipo || "span");
        if (clase) { el.className = clase; }
        if (texto !== undefined) { el.textContent = texto; }
        return el;
    }

    function mostrar(tipo, mensaje) {
        var clave = TIPOS[tipo] ? tipo : "info";
        var datos = TIPOS[clave];
        var toast = crear("toast toast-md toast-" + clave, undefined, "div");
        toast.setAttribute("role", "alert");
        toast.setAttribute("aria-live", "assertive");
        toast.setAttribute("aria-atomic", "true");

        var fila = crear("d-flex align-items-start gap-3 p-3", undefined, "div");
        var icono = crear("material-symbols-rounded toast-icono", datos.icono);
        icono.setAttribute("aria-hidden", "true");
        var texto = crear("flex-grow-1", undefined, "div");
        var titulo = crear("d-block", datos.titulo, "strong");
        texto.appendChild(titulo);
        texto.appendChild(crear("", mensaje));
        var cerrar = crear("btn-close", undefined, "button");
        cerrar.type = "button";
        cerrar.setAttribute("data-bs-dismiss", "toast");
        cerrar.setAttribute("aria-label", "Cerrar");
        fila.appendChild(icono);
        fila.appendChild(texto);
        fila.appendChild(cerrar);
        toast.appendChild(fila);
        toast.appendChild(crear("toast-progreso", undefined, "div"));

        contenedor().appendChild(toast);
        toast.addEventListener("hidden.bs.toast", function () { toast.remove(); });
        activar(toast);
    }

    document.addEventListener("DOMContentLoaded", function () {
        document.querySelectorAll("#contenedor-toasts .toast").forEach(activar);
    });

    global.Toast = { mostrar: mostrar };
})(window);
