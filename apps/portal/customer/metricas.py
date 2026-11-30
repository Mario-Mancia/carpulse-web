"""Métricas del vehículo (Fase 7 y 9.5): alertas, rendimiento, gasto y kilometraje, explicadas en palabras sencillas."""
from decimal import Decimal

from django.shortcuts import render
from django.utils import timezone

from apps.control.selectors import metricas as selector_control
from apps.core.series import (
    DIA,
    MES,
    agrupar_para,
    ayuda,
    cubetas,
    desde_para,
    etiqueta_corta,
    etiqueta_larga,
    grafica,
    inicio_de,
    periodo_valido,
)
from apps.core.unidades import de_km, rendimiento_valor, sigla_distancia, sigla_volumen, texto_consumo, texto_costo, texto_distancia
from apps.portal.customer import graficas
from apps.portal.customer.views import _VehiculoView
from apps.telemetria.models import Alerta
from apps.telemetria.selectors import metricas as selector_alertas

PERIODO_DEFECTO = 90
PERIODOS = ((30, "30 días"), (90, "90 días"), (365, "12 meses"))
TEXTO_PERIODO = {30: "30 días", 90: "90 días", 365: "12 meses"}


def titular(total, criticas, periodo):
    """Una frase que resume el periodo."""
    if not total:
        return f"En los últimos {periodo} tu vehículo no tuvo alertas."
    plural_total = "alerta" if total == 1 else "alertas"
    if not criticas:
        return f"En los últimos {periodo} tu vehículo tuvo {total} {plural_total}, ninguna crítica."
    plural_criticas = "crítica" if criticas == 1 else "críticas"
    return f"En los últimos {periodo} tu vehículo tuvo {total} {plural_total}, {criticas} {plural_criticas}."


def construir(cliente, vehiculo, dias, hoy=None):
    """Todo lo que muestra la pantalla de métricas de un vehículo, en las unidades del cliente."""
    hoy = hoy or timezone.localdate()
    desde = desde_para(dias, hoy)
    agrupar = agrupar_para(dias)
    inicio = inicio_de(desde)
    distancia, volumen = cliente.unidad_distancia, cliente.unidad_volumen
    sigla_d, sigla_v = sigla_distancia(distancia), sigla_volumen(volumen)
    periodo = TEXTO_PERIODO[dias]

    g_alertas = graficas.alertas_en_el_tiempo(vehiculo, desde, hoy, agrupar, inicio)
    g_tipos = graficas.tipos_de_alerta(vehiculo, inicio, f"en los últimos {periodo}")

    # Rendimiento entre tanques llenos
    tramos = selector_control.tramos_desde(vehiculo, desde)
    unidad_rendimiento = f"{sigla_d}/{sigla_v}"
    valores_rendimiento = [rendimiento_valor(t.km, t.litros, distancia, volumen) or 0 for t in tramos]
    promedio = texto_consumo(sum(t.km for t in tramos), sum((t.litros for t in tramos), Decimal("0")), distancia, volumen)
    if not tramos:
        para_ti = "Todavía no hay suficientes recargas con el tanque lleno para calcularlo."
    elif len(tramos) >= 2 and valores_rendimiento[0] and valores_rendimiento[-1] < valores_rendimiento[0] * 0.95:
        para_ti = f"Tu promedio en este periodo es {promedio}, pero el último tanque rindió menos que el primero."
    elif len(tramos) >= 2 and valores_rendimiento[-1] > valores_rendimiento[0] * 1.05:
        para_ti = f"Tu promedio en este periodo es {promedio}, y el último tanque rindió más que el primero."
    else:
        para_ti = f"Tu promedio en este periodo es {promedio}."
    g_rendimiento = grafica(
        "g-rendimiento",
        "linea",
        "Rendimiento por tramo",
        [etiqueta_corta(t.recarga.fecha, DIA) for t in tramos],
        [{"nombre": unidad_rendimiento, "tono": "s1", "valores": valores_rendimiento}],
        titulos=[f"Tramo hasta el {t.recarga.fecha:%d/%m/%Y}" for t in tramos],
        subtitulo=f"Cuántos {sigla_d} recorres con cada {sigla_v} de combustible.",
        icono="local_gas_station",
        encabezado="Tramo",
        sufijo=unidad_rendimiento,
        decimales=1,
        ayuda=ayuda(
            f"Cuántos {sigla_d} recorriste por cada {sigla_v} de combustible entre un tanque lleno y el siguiente.",
            "Si la línea sube, tu vehículo rinde más. Si baja, gasta más combustible por cada recorrido.",
            para_ti,
        ),
    )

    # Gasto por mes
    meses = cubetas(desde, hoy, MES)
    combustible, servicios = selector_control.gasto_por_mes(vehiculo, desde)
    total_combustible = sum(combustible.values())
    total_servicios = sum(servicios.values())
    gasto_total = Decimal(str(total_combustible + total_servicios))
    if gasto_total:
        para_ti = (
            f"Gastaste {texto_costo(gasto_total)} en total: {texto_costo(Decimal(str(total_combustible)))} en combustible "
            f"y {texto_costo(Decimal(str(total_servicios)))} en servicios."
        )
    else:
        para_ti = "Todavía no hay recargas ni servicios con costo en este periodo."
    g_gasto = grafica(
        "g-gasto",
        "columnas",
        "Gasto por mes",
        [etiqueta_corta(m, MES) for m in meses],
        [
            {"nombre": "Combustible", "tono": "s1", "valores": [combustible.get(m, 0) for m in meses]},
            {"nombre": "Servicios", "tono": "s2", "valores": [servicios.get(m, 0) for m in meses]},
        ],
        titulos=[etiqueta_larga(m, MES) for m in meses],
        subtitulo="Solo cuentan los registros que tienen costo.",
        icono="payments",
        prefijo="$",
        decimales=2,
        ayuda=ayuda(
            "Cuánto dinero se fue cada mes en combustible y en servicios del vehículo.",
            "Cada columna es un mes. La parte de abajo es el combustible y la de arriba, los servicios.",
            para_ti,
        ),
    )

    # Kilometraje registrado
    puntos = selector_control.puntos_kilometraje(vehiculo, desde)
    if len(puntos) >= 2:
        para_ti = f"En este periodo el kilometraje registrado subió {texto_distancia(puntos[-1][1] - puntos[0][1], distancia)}."
    else:
        para_ti = "Todavía no hay suficientes registros para ver cuánto recorriste."
    g_km = grafica(
        "g-km",
        "linea",
        "Kilometraje registrado",
        [etiqueta_corta(f, DIA) for f, _ in puntos],
        [{"nombre": f"Kilometraje ({sigla_d})", "tono": "s1", "valores": [de_km(km, distancia) for _, km in puntos]}],
        titulos=[f"{f:%d/%m/%Y}" for f, _ in puntos],
        subtitulo="Lo que fueron registrando tus servicios, tus recargas y el dispositivo.",
        icono="speed",
        encabezado="Fecha",
        sufijo=sigla_d,
        ayuda=ayuda(
            "El kilometraje de tu vehículo cada vez que se registró.",
            "La línea siempre sube: mientras más empinada, más manejaste en esos días.",
            para_ti,
        ),
    )

    conteo = selector_alertas.conteo_alertas(Alerta.objects.filter(vehiculo=vehiculo), inicio)
    return {
        "vehiculo": vehiculo,
        "dias": dias,
        "periodos": PERIODOS,
        "desde": desde,
        "hasta": hoy,
        "titular": titular(conteo["total"], conteo["criticas"], periodo),
        "kpi": {
            "alertas": conteo["total"],
            "criticas": conteo["criticas"],
            "rendimiento": promedio,
            "gasto": texto_costo(gasto_total),
        },
        "graficas": {
            "alertas": g_alertas,
            "tipos": g_tipos,
            "rendimiento": g_rendimiento,
            "gasto": g_gasto,
            "km": g_km,
        },
    }


class MetricasView(_VehiculoView):
    template_name = "customer/metricas.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        dias = periodo_valido(request.GET.get("dias"), PERIODO_DEFECTO)
        return render(request, self.template_name, construir(cliente, vehiculo, dias))
