"""Métricas del vehículo (Fase 7): alertas, rendimiento, gasto y kilometraje, con selector de periodo."""
from decimal import Decimal

from django.shortcuts import render
from django.utils import timezone

from apps.control.selectors import metricas as selector_control
from apps.core.series import (
    DIA,
    MES,
    agrupar_para,
    cubetas,
    desde_para,
    etiqueta_corta,
    etiqueta_larga,
    grafica,
    inicio_de,
    periodo_valido,
    valores_por_cubeta,
)
from apps.core.unidades import de_km, rendimiento_valor, sigla_distancia, sigla_volumen, texto_consumo, texto_costo
from apps.portal.customer.views import _VehiculoView
from apps.telemetria.models import Alerta, TipoAlerta
from apps.telemetria.selectors import metricas as selector_alertas

PERIODO_DEFECTO = 90
PERIODOS = ((30, "30 días"), (90, "90 días"), (365, "12 meses"))
NOMBRE_CUBETA = {"dia": "día", "semana": "semana", "mes": "mes"}
MAXIMO_TIPOS = 8


def construir(cliente, vehiculo, dias, hoy=None):
    """Todo lo que muestra la pantalla de métricas de un vehículo, en las unidades del cliente."""
    hoy = hoy or timezone.localdate()
    desde = desde_para(dias, hoy)
    agrupar = agrupar_para(dias)
    inicio = inicio_de(desde)
    distancia, volumen = cliente.unidad_distancia, cliente.unidad_volumen
    sigla_d, sigla_v = sigla_distancia(distancia), sigla_volumen(volumen)

    # Alertas en el tiempo
    consulta = Alerta.objects.filter(vehiculo=vehiculo)
    fechas = cubetas(desde, hoy, agrupar)
    por_cubeta = selector_alertas.alertas_por_cubeta(consulta, inicio, agrupar)
    g_alertas = grafica(
        "g-alertas",
        "columnas",
        "Alertas en el tiempo",
        [etiqueta_corta(f, agrupar) for f in fechas],
        [
            {"nombre": "Críticas", "tono": "critica", "valores": valores_por_cubeta(fechas, por_cubeta, "criticas")},
            {"nombre": "Advertencias", "tono": "advertencia", "valores": valores_por_cubeta(fechas, por_cubeta, "advertencias")},
            {"nombre": "Informativas", "tono": "info", "valores": valores_por_cubeta(fechas, por_cubeta, "informativas")},
        ],
        titulos=[etiqueta_larga(f, agrupar) for f in fechas],
        subtitulo=f"Alertas que generó el dispositivo, por {NOMBRE_CUBETA[agrupar]}.",
        icono="notifications",
        descripcion="Alertas por periodo, separadas por severidad",
    )

    # Tipos de alerta más frecuentes
    tipos = selector_alertas.alertas_por_tipo(consulta, inicio)[:MAXIMO_TIPOS]
    g_tipos = grafica(
        "g-tipos",
        "barras",
        "Qué alertas se repiten más",
        [TipoAlerta(codigo).label for codigo, _ in tipos],
        [{"nombre": "Alertas", "tono": "s1", "valores": [cantidad for _, cantidad in tipos]}],
        subtitulo="Los tipos de alerta con más avisos en el periodo.",
        icono="leaderboard",
        encabezado="Tipo",
    )

    # Rendimiento entre tanques llenos
    tramos = selector_control.tramos_desde(vehiculo, desde)
    unidad_rendimiento = f"{sigla_d}/{sigla_v}"
    g_rendimiento = grafica(
        "g-rendimiento",
        "linea",
        "Rendimiento por tramo",
        [etiqueta_corta(t.recarga.fecha, DIA) for t in tramos],
        [
            {
                "nombre": unidad_rendimiento,
                "tono": "s1",
                "valores": [rendimiento_valor(t.km, t.litros, distancia, volumen) or 0 for t in tramos],
            }
        ],
        titulos=[f"Tramo hasta el {t.recarga.fecha:%d/%m/%Y}" for t in tramos],
        subtitulo=f"{unidad_rendimiento} entre tanques llenos consecutivos. Más es mejor.",
        icono="local_gas_station",
        encabezado="Tramo",
        sufijo=unidad_rendimiento,
        decimales=1,
    )

    # Gasto por mes
    meses = cubetas(desde, hoy, MES)
    combustible, servicios = selector_control.gasto_por_mes(vehiculo, desde)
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
    )
    gasto_total = Decimal(str(sum(combustible.values()) + sum(servicios.values())))

    # Kilometraje registrado
    puntos = selector_control.puntos_kilometraje(vehiculo, desde)
    g_km = grafica(
        "g-km",
        "linea",
        "Kilometraje registrado",
        [etiqueta_corta(f, DIA) for f, _ in puntos],
        [{"nombre": f"Kilometraje ({sigla_d})", "tono": "s1", "valores": [de_km(km, distancia) for _, km in puntos]}],
        titulos=[f"{f:%d/%m/%Y}" for f, _ in puntos],
        subtitulo="Lo que fueron registrando los servicios, las recargas y el dispositivo.",
        icono="speed",
        encabezado="Fecha",
        sufijo=sigla_d,
    )

    conteo = selector_alertas.conteo_alertas(consulta, inicio)
    return {
        "vehiculo": vehiculo,
        "dias": dias,
        "periodos": PERIODOS,
        "desde": desde,
        "hasta": hoy,
        "kpi": {
            "alertas": conteo["total"],
            "criticas": conteo["criticas"],
            "rendimiento": texto_consumo(
                sum(t.km for t in tramos), sum((t.litros for t in tramos), Decimal("0")), distancia, volumen
            ),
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
