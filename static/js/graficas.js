/* Gráficas SVG de CarPulse (Fase 7). Sin dependencias.
 *
 * Cada gráfica es un <div class="grafica" data-grafica="ID"> y sus datos viven en <script type="application/json" id="ID">
 * (los arma apps/core/series.py). Tipos: "columnas" (apiladas si hay varias series), "barras" (horizontales) y "linea".
 * Los colores salen de variables CSS (static/css/graficas.css), así que cambiar de tema no obliga a redibujar.
 */
(function (raiz) {
    "use strict";

    var NS = "http://www.w3.org/2000/svg";
    var ALTO_COLUMNAS = 264;
    var FILA_BARRAS = 46;
    var GROSOR_MAXIMO = 24;
    var HUECO = 2;

    /** Cuánto se agranda el texto cuando la persona activó "Texto grande" (afecta márgenes y etiquetas). */
    function factorTexto() {
        return typeof document !== "undefined" && document.documentElement.getAttribute("data-texto") === "grande" ? 1.25 : 1;
    }

    // ---------- Utilidades puras ----------

    function agrupar(texto) {
        return texto.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
    }

    function formato(valor, decimales, prefijo) {
        var negativo = valor < 0;
        var partes = Math.abs(valor).toFixed(decimales).split(".");
        var texto = agrupar(partes[0]) + (partes[1] ? "." + partes[1] : "");
        return (negativo ? "-" : "") + (prefijo || "") + texto;
    }

    /** Marcas "bonitas" (pasos 1, 2, 5 por una potencia de 10) que cubren [minimo, maximo]. */
    function escala(minimo, maximo, entero) {
        if (!(maximo > minimo)) { maximo = minimo + 1; }
        var bruto = (maximo - minimo) / 4;
        var magnitud = Math.pow(10, Math.floor(Math.log10(bruto)));
        var f = bruto / magnitud;
        var paso = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * magnitud;
        if (entero && paso < 1) { paso = 1; }
        var inicio = Math.floor(minimo / paso + 1e-9) * paso;
        var fin = Math.ceil(maximo / paso - 1e-9) * paso;
        if (fin <= inicio) { fin = inicio + paso; }
        var marcas = [];
        for (var valor = inicio; valor <= fin + paso / 1000; valor += paso) {
            marcas.push(Math.round(valor * 1e6) / 1e6);
        }
        var decimales = paso >= 1 ? 0 : Math.ceil(-Math.log10(paso) - 1e-9);
        return { min: inicio, max: fin, paso: paso, marcas: marcas, decimales: decimales };
    }

    function sumar(lista) {
        var total = 0;
        for (var i = 0; i < lista.length; i++) { total += lista[i]; }
        return total;
    }

    function maximoDe(lista) {
        return lista.length ? Math.max.apply(null, lista) : 0;
    }

    function minimoDe(lista) {
        return lista.length ? Math.min.apply(null, lista) : 0;
    }

    // ---------- DOM ----------

    function el(nombre, atributos, texto) {
        var nodo = document.createElementNS(NS, nombre);
        for (var clave in (atributos || {})) {
            if (Object.prototype.hasOwnProperty.call(atributos, clave)) { nodo.setAttribute(clave, atributos[clave]); }
        }
        if (texto !== undefined) { nodo.textContent = texto; }
        return nodo;
    }

    function trazoRedondeado(x, y, ancho, alto, radio, arriba) {
        // Rectángulo con las dos esquinas del extremo de datos redondeadas (arriba) o de la derecha (!arriba).
        var r = Math.max(0, Math.min(radio, ancho / 2, alto / 2));
        if (arriba) {
            return "M" + x + "," + (y + alto) + "V" + (y + r) + "Q" + x + "," + y + " " + (x + r) + "," + y +
                "H" + (x + ancho - r) + "Q" + (x + ancho) + "," + y + " " + (x + ancho) + "," + (y + r) +
                "V" + (y + alto) + "Z";
        }
        return "M" + x + "," + y + "H" + (x + ancho - r) + "Q" + (x + ancho) + "," + y + " " + (x + ancho) + "," + (y + r) +
            "V" + (y + alto - r) + "Q" + (x + ancho) + "," + (y + alto) + " " + (x + ancho - r) + "," + (y + alto) +
            "H" + x + "Z";
    }

    function Tooltip(contenedor) {
        var caja = document.createElement("div");
        caja.className = "grafica-tooltip";
        caja.setAttribute("hidden", "");
        contenedor.appendChild(caja);

        function mostrar(titulo, filas, x, y) {
            while (caja.firstChild) { caja.removeChild(caja.firstChild); }
            var cabecera = document.createElement("div");
            cabecera.className = "grafica-tooltip-titulo";
            cabecera.textContent = titulo;
            caja.appendChild(cabecera);
            filas.forEach(function (fila) {
                var linea = document.createElement("div");
                linea.className = "grafica-tooltip-fila";
                if (fila.tono) {
                    var muestra = document.createElement("span");
                    muestra.className = "leyenda-muestra tono-" + fila.tono;
                    linea.appendChild(muestra);
                }
                var nombre = document.createElement("span");
                nombre.className = "grafica-tooltip-nombre";
                nombre.textContent = fila.nombre;
                var valor = document.createElement("strong");
                valor.textContent = fila.texto;
                linea.appendChild(nombre);
                linea.appendChild(valor);
                caja.appendChild(linea);
            });
            caja.removeAttribute("hidden");
            var ancho = caja.offsetWidth || 160;
            var alto = caja.offsetHeight || 60;
            var izquierda = x + 14;
            if (izquierda + ancho > contenedor.clientWidth) { izquierda = Math.max(0, x - ancho - 14); }
            var arriba = Math.max(0, Math.min(y - alto / 2, contenedor.clientHeight - alto));
            caja.style.left = izquierda + "px";
            caja.style.top = arriba + "px";
        }

        function ocultar() { caja.setAttribute("hidden", ""); }

        return { mostrar: mostrar, ocultar: ocultar };
    }

    function filasDe(datos, indice, conTotal) {
        var filas = datos.series.map(function (serie) {
            return { tono: serie.tono, nombre: serie.nombre, texto: serie.textos[indice] };
        });
        if (conTotal && datos.series.length > 1) {
            var total = sumar(datos.series.map(function (s) { return s.valores[indice]; }));
            filas.push({ nombre: "Total", texto: formato(total, datos.decimales, datos.prefijo) });
        }
        return filas;
    }

    function ejeY(svg, esc, m, ancho, alto, prefijo) {
        var altoUtil = alto - m.t - m.b;
        esc.marcas.forEach(function (marca) {
            var y = m.t + altoUtil - ((marca - esc.min) / (esc.max - esc.min)) * altoUtil;
            svg.appendChild(el("line", { x1: m.l, x2: ancho - m.r, y1: y, y2: y, class: marca === esc.min ? "g-base" : "g-rejilla" }));
            svg.appendChild(el("text", { x: m.l - 8, y: y + 4, "text-anchor": "end", class: "g-texto" }, formato(marca, esc.decimales, prefijo)));
        });
        return function (valor) {
            return m.t + altoUtil - ((valor - esc.min) / (esc.max - esc.min)) * altoUtil;
        };
    }

    function margenIzquierdo(esc, prefijo) {
        var mayor = 0;
        esc.marcas.forEach(function (marca) {
            mayor = Math.max(mayor, formato(marca, esc.decimales, prefijo).length);
        });
        return 14 + mayor * 7 * factorTexto();
    }

    function etiquetasX(svg, etiquetas, posicion, anchoDisponible, y) {
        var largo = 0;
        etiquetas.forEach(function (e) { largo = Math.max(largo, e.length); });
        var ocupa = largo * 6.4 * factorTexto() + 14;
        var cada = Math.max(1, Math.ceil((ocupa * etiquetas.length) / anchoDisponible));
        etiquetas.forEach(function (texto, i) {
            if (i % cada !== 0) { return; }
            svg.appendChild(el("text", { x: posicion(i), y: y, "text-anchor": "middle", class: "g-texto" }, texto));
        });
    }

    // ---------- Tipos de gráfica ----------

    function columnas(contenedor, datos, tooltip) {
        var n = datos.etiquetas.length;
        var ancho = Math.max(contenedor.clientWidth, 260);
        var alto = ALTO_COLUMNAS;
        var totales = datos.etiquetas.map(function (_, i) {
            return sumar(datos.series.map(function (s) { return s.valores[i]; }));
        });
        var esc = escala(0, maximoDe(totales), datos.decimales === 0);
        var m = { t: 12, r: 8, b: 28 * factorTexto(), l: margenIzquierdo(esc, datos.prefijo) };
        var svg = el("svg", { viewBox: "0 0 " + ancho + " " + alto, width: ancho, height: alto, "aria-hidden": "true", focusable: "false" });
        var y = ejeY(svg, esc, m, ancho, alto, datos.prefijo);
        var banda = (ancho - m.l - m.r) / n;
        var grosor = Math.min(GROSOR_MAXIMO, banda * 0.7);

        datos.etiquetas.forEach(function (_, i) {
            var x = m.l + i * banda + (banda - grosor) / 2;
            var ultimo = -1;
            datos.series.forEach(function (serie, k) { if (serie.valores[i] > 0) { ultimo = k; } });
            var acumulado = 0;
            var dibujados = 0;
            datos.series.forEach(function (serie, k) {
                var valor = serie.valores[i];
                if (!(valor > 0)) { return; }
                var tope = y(acumulado + valor);
                var inferior = y(acumulado);
                var h = Math.max(inferior - tope, 3);
                var yy = inferior - h;
                var alturaSegmento = Math.max(h - (dibujados > 0 ? HUECO : 0), 1);
                var d = k === ultimo
                    ? trazoRedondeado(x, yy, grosor, alturaSegmento, 4, true)
                    : "M" + x + "," + yy + "h" + grosor + "v" + alturaSegmento + "h" + (-grosor) + "Z";
                svg.appendChild(el("path", { d: d, class: "g-marca tono-" + serie.tono }));
                acumulado += valor;
                dibujados += 1;
            });
        });

        etiquetasX(svg, datos.etiquetas, function (i) { return m.l + i * banda + banda / 2; }, ancho - m.l - m.r, alto - 8);

        datos.etiquetas.forEach(function (_, i) {
            var zona = el("rect", { x: m.l + i * banda, y: m.t, width: banda, height: alto - m.t - m.b, class: "g-zona" });
            zona.addEventListener("pointerenter", function (e) { mostrar(e, i); });
            zona.addEventListener("pointermove", function (e) { mostrar(e, i); });
            zona.addEventListener("pointerleave", function () { tooltip.ocultar(); });
            svg.appendChild(zona);
        });

        function mostrar(evento, i) {
            var caja = contenedor.getBoundingClientRect();
            tooltip.mostrar(datos.titulos[i], filasDe(datos, i, true), evento.clientX - caja.left, evento.clientY - caja.top);
        }
        contenedor.insertBefore(svg, contenedor.firstChild);
    }

    function linea(contenedor, datos, tooltip) {
        var n = datos.etiquetas.length;
        var ancho = Math.max(contenedor.clientWidth, 260);
        var alto = ALTO_COLUMNAS;
        var todos = [];
        datos.series.forEach(function (s) { todos = todos.concat(s.valores); });
        var minimo = minimoDe(todos);
        var maximo = maximoDe(todos);
        var desdeCero = minimo <= maximo * 0.5;
        var esc = escala(desdeCero ? Math.min(0, minimo) : minimo, maximo, datos.decimales === 0);
        var m = { t: 14, r: 14, b: 28 * factorTexto(), l: margenIzquierdo(esc, datos.prefijo) };
        var svg = el("svg", { viewBox: "0 0 " + ancho + " " + alto, width: ancho, height: alto, "aria-hidden": "true", focusable: "false" });
        var y = ejeY(svg, esc, m, ancho, alto, datos.prefijo);
        var relleno = 12;
        var util = ancho - m.l - m.r - 2 * relleno;
        var xs = datos.etiquetas.map(function (_, i) {
            return n === 1 ? m.l + (ancho - m.l - m.r) / 2 : m.l + relleno + (i * util) / (n - 1);
        });

        datos.series.forEach(function (serie) {
            var puntos = serie.valores.map(function (v, i) { return xs[i] + "," + y(v); });
            if (datos.series.length === 1 && n > 1) {
                var area = "M" + xs[0] + "," + y(esc.min) + "L" + puntos.join("L") + "L" + xs[n - 1] + "," + y(esc.min) + "Z";
                svg.appendChild(el("path", { d: area, class: "g-area tono-" + serie.tono }));
            }
            if (n > 1) { svg.appendChild(el("polyline", { points: puntos.join(" "), class: "g-linea tono-" + serie.tono })); }
            if (n <= 40) {
                serie.valores.forEach(function (v, i) {
                    svg.appendChild(el("circle", { cx: xs[i], cy: y(v), r: 4, class: "g-punto tono-" + serie.tono }));
                });
            }
        });

        etiquetasX(svg, datos.etiquetas, function (i) { return xs[i]; }, ancho - m.l - m.r, alto - 8);

        var guia = el("line", { x1: 0, x2: 0, y1: m.t, y2: alto - m.b, class: "g-guia", visibility: "hidden" });
        svg.appendChild(guia);
        var zona = el("rect", { x: m.l, y: m.t, width: ancho - m.l - m.r, height: alto - m.t - m.b, class: "g-zona g-zona-ancha" });
        function cercano(evento) {
            var caja = svg.getBoundingClientRect();
            var px = ((evento.clientX - caja.left) / (caja.width || ancho)) * ancho;
            var mejor = 0;
            for (var i = 1; i < n; i++) { if (Math.abs(xs[i] - px) < Math.abs(xs[mejor] - px)) { mejor = i; } }
            return mejor;
        }
        function mostrar(evento) {
            var i = cercano(evento);
            guia.setAttribute("x1", xs[i]);
            guia.setAttribute("x2", xs[i]);
            guia.setAttribute("visibility", "visible");
            var caja = contenedor.getBoundingClientRect();
            tooltip.mostrar(datos.titulos[i], filasDe(datos, i, false), evento.clientX - caja.left, evento.clientY - caja.top);
        }
        zona.addEventListener("pointerenter", mostrar);
        zona.addEventListener("pointermove", mostrar);
        zona.addEventListener("pointerleave", function () { guia.setAttribute("visibility", "hidden"); tooltip.ocultar(); });
        svg.appendChild(zona);
        contenedor.insertBefore(svg, contenedor.firstChild);
    }

    function barras(contenedor, datos, tooltip) {
        var n = datos.etiquetas.length;
        var ancho = Math.max(contenedor.clientWidth, 260);
        var alto = n * FILA_BARRAS + 4;
        var serie = datos.series[0];
        var maximo = Math.max(maximoDe(serie.valores), 1);
        var util = ancho - 64;
        var svg = el("svg", { viewBox: "0 0 " + ancho + " " + alto, width: ancho, height: alto, "aria-hidden": "true", focusable: "false" });

        datos.etiquetas.forEach(function (texto, i) {
            var arriba = i * FILA_BARRAS + 2;
            var largo = Math.max((serie.valores[i] / maximo) * util, serie.valores[i] > 0 ? 3 : 0);
            svg.appendChild(el("text", { x: 0, y: arriba + 13, class: "g-texto g-etiqueta" }, texto));
            svg.appendChild(el("path", { d: trazoRedondeado(0, arriba + 20, largo, 14, 4, false), class: "g-marca tono-" + serie.tono }));
            svg.appendChild(el("text", { x: largo + 8, y: arriba + 31, class: "g-valor" }, serie.textos[i]));
            var zona = el("rect", { x: 0, y: arriba - 2, width: ancho, height: FILA_BARRAS, class: "g-zona" });
            zona.addEventListener("pointerenter", function (e) { mostrar(e, i); });
            zona.addEventListener("pointermove", function (e) { mostrar(e, i); });
            zona.addEventListener("pointerleave", function () { tooltip.ocultar(); });
            svg.appendChild(zona);
        });

        function mostrar(evento, i) {
            var caja = contenedor.getBoundingClientRect();
            tooltip.mostrar(datos.etiquetas[i], filasDe(datos, i, false), evento.clientX - caja.left, evento.clientY - caja.top);
        }
        contenedor.insertBefore(svg, contenedor.firstChild);
    }

    /** Un trozo de dona: sector entre dos ángulos (en radianes) y dos radios. */
    function sector(cx, cy, radioExterior, radioInterior, inicio, fin) {
        var x1 = cx + radioExterior * Math.cos(inicio);
        var y1 = cy + radioExterior * Math.sin(inicio);
        var x2 = cx + radioExterior * Math.cos(fin);
        var y2 = cy + radioExterior * Math.sin(fin);
        var x3 = cx + radioInterior * Math.cos(fin);
        var y3 = cy + radioInterior * Math.sin(fin);
        var x4 = cx + radioInterior * Math.cos(inicio);
        var y4 = cy + radioInterior * Math.sin(inicio);
        var grande = fin - inicio > Math.PI ? 1 : 0;
        return "M" + x1 + "," + y1 + "A" + radioExterior + "," + radioExterior + " 0 " + grande + " 1 " + x2 + "," + y2 +
            "L" + x3 + "," + y3 + "A" + radioInterior + "," + radioInterior + " 0 " + grande + " 0 " + x4 + "," + y4 + "Z";
    }

    function dona(contenedor, datos, tooltip) {
        var partes = datos.partes || [];
        if (!partes.length) { return; }
        var lado = Math.max(Math.min(contenedor.clientWidth, 300), 200);
        var cx = lado / 2;
        var cy = lado / 2;
        var exterior = lado / 2 - 4;
        var interior = exterior * 0.62;
        var total = sumar(partes.map(function (p) { return p.valor; }));
        var svg = el("svg", { viewBox: "0 0 " + lado + " " + lado, width: lado, height: lado, "aria-hidden": "true", focusable: "false" });

        function atender(nodo, parte) {
            function mostrar(evento) {
                var caja = contenedor.getBoundingClientRect();
                tooltip.mostrar(parte.nombre, [{ tono: parte.tono, nombre: datos.centro.texto, texto: parte.texto + " (" + parte.pct + "%)" }],
                    evento.clientX - caja.left, evento.clientY - caja.top);
            }
            nodo.addEventListener("pointerenter", mostrar);
            nodo.addEventListener("pointermove", mostrar);
            nodo.addEventListener("pointerleave", function () { tooltip.ocultar(); });
        }

        if (partes.length === 1) {
            var anillo = el("circle", { cx: cx, cy: cy, r: (exterior + interior) / 2, "stroke-width": exterior - interior, class: "g-anillo g-trozo tono-" + partes[0].tono });
            atender(anillo, partes[0]);
            svg.appendChild(anillo);
        } else {
            var angulo = -Math.PI / 2;
            var hueco = 0.025;
            partes.forEach(function (parte) {
                var ancho = (parte.valor / total) * 2 * Math.PI;
                var inicio = angulo + hueco / 2;
                var fin = Math.max(angulo + ancho - hueco / 2, inicio + 0.001);
                var trozo = el("path", { d: sector(cx, cy, exterior, interior, inicio, fin), class: "g-trozo tono-" + parte.tono });
                atender(trozo, parte);
                svg.appendChild(trozo);
                angulo += ancho;
            });
        }
        svg.appendChild(el("text", { x: cx, y: cy + 4, "text-anchor": "middle", class: "g-centro-valor" }, datos.centro.valor));
        svg.appendChild(el("text", { x: cx, y: cy + 24 * factorTexto(), "text-anchor": "middle", class: "g-centro-texto" }, datos.centro.texto));
        contenedor.insertBefore(svg, contenedor.firstChild);
    }

    var TIPOS = { columnas: columnas, linea: linea, barras: barras, dona: dona };

    function dibujar(contenedor, datos) {
        var anterior = contenedor.querySelector("svg");
        if (anterior) { contenedor.removeChild(anterior); }
        var caja = contenedor.querySelector(".grafica-tooltip");
        if (caja) { contenedor.removeChild(caja); }
        var dibujo = TIPOS[datos.tipo];
        contenedor.classList.toggle("grafica-dona", datos.tipo === "dona");
        if (!dibujo || !datos.etiquetas.length) { return; }
        dibujo(contenedor, datos, Tooltip(contenedor));
    }

    function iniciar() {
        var contenedores = document.querySelectorAll("[data-grafica]");
        Array.prototype.forEach.call(contenedores, function (contenedor) {
            var fuente = document.getElementById(contenedor.getAttribute("data-grafica"));
            if (!fuente) { return; }
            var datos;
            try { datos = JSON.parse(fuente.textContent); } catch (error) { return; }
            var anchoPrevio = 0;
            function pintar(forzar) {
                var ancho = contenedor.clientWidth;
                if (!ancho || (ancho === anchoPrevio && forzar !== true)) { return; }
                anchoPrevio = ancho;
                dibujar(contenedor, datos);
            }
            pintar();
            document.addEventListener("texto:cambio", function () { pintar(true); });
            if (typeof ResizeObserver !== "undefined") {
                var espera = null;
                new ResizeObserver(function () {
                    clearTimeout(espera);
                    espera = setTimeout(pintar, 120);
                }).observe(contenedor);
            } else {
                window.addEventListener("resize", pintar);
            }
        });
    }

    raiz.CarPulseGraficas = { escala: escala, formato: formato, dibujar: dibujar };
    if (typeof document !== "undefined" && document.addEventListener) {
        if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", iniciar); } else { iniciar(); }
    }
})(typeof window !== "undefined" ? window : globalThis);
