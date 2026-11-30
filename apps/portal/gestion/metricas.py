"""Métricas de la plataforma (Fase 7): solo cifras agrupadas, sin detalle de ningún cliente."""
from django.shortcuts import render
from django.utils import timezone
from django.views import View

from apps.clientes.selectors.metricas import clientes_por_cubeta
from apps.core.series import (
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
from apps.dispositivos.selectors.dispositivos import resumen_dispositivos
from apps.dispositivos.selectors.metricas import vinculaciones_por_cubeta
from apps.portal.mixins import OperadorRequeridoMixin
from apps.telemetria.models import TipoAlerta
from apps.telemetria.selectors import metricas as selector_alertas

PERIODO_DEFECTO = 30
PERIODOS = ((30, "30 días"), (90, "90 días"), (365, "12 meses"))
NOMBRE_CUBETA = {"dia": "día", "semana": "semana", "mes": "mes"}
MAXIMO_TIPOS = 8


def _porcentaje(valor, total):
    return round(valor * 100 / total, 1) if total else 0


def partes_de_dispositivos(resumen):
    """Cómo se reparten los dispositivos (para la barra segmentada)."""
    total = resumen["total"]
    partes = []
    for nombre, tono, valor in (
        ("Vinculados", "s1", resumen["vinculados"]),
        ("Disponibles", "neutro", resumen["disponibles"]),
        ("Bloqueados", "critica", resumen["bloqueados"]),
    ):
        pct = _porcentaje(valor, total)
        partes.append({"nombre": nombre, "tono": tono, "valor": valor, "pct": pct, "ancho": f"{pct:.1f}"})
    return partes


def construir(dias, hoy=None):
    hoy = hoy or timezone.localdate()
    desde = desde_para(dias, hoy)
    agrupar = agrupar_para(dias)
    inicio = inicio_de(desde)
    fechas = cubetas(desde, hoy, agrupar)
    etiquetas = [etiqueta_corta(f, agrupar) for f in fechas]
    titulos = [etiqueta_larga(f, agrupar) for f in fechas]
    unidad = NOMBRE_CUBETA[agrupar]

    consulta = selector_alertas.alertas_globales()
    alertas = selector_alertas.alertas_por_cubeta(consulta, inicio, agrupar)
    g_alertas = grafica(
        "g-alertas",
        "columnas",
        "Alertas recibidas",
        etiquetas,
        [
            {"nombre": "Críticas", "tono": "critica", "valores": valores_por_cubeta(fechas, alertas, "criticas")},
            {"nombre": "Advertencias", "tono": "advertencia", "valores": valores_por_cubeta(fechas, alertas, "advertencias")},
            {"nombre": "Informativas", "tono": "info", "valores": valores_por_cubeta(fechas, alertas, "informativas")},
        ],
        titulos=titulos,
        subtitulo=f"Alertas de todos los dispositivos, por {unidad}.",
        icono="notifications",
        descripcion="Alertas recibidas por periodo, separadas por severidad",
    )

    tipos = selector_alertas.alertas_por_tipo(consulta, inicio)[:MAXIMO_TIPOS]
    g_tipos = grafica(
        "g-tipos",
        "barras",
        "Tipos de alerta más frecuentes",
        [TipoAlerta(codigo).label for codigo, _ in tipos],
        [{"nombre": "Alertas", "tono": "s1", "valores": [cantidad for _, cantidad in tipos]}],
        subtitulo="Los tipos con más avisos en el periodo.",
        icono="leaderboard",
        encabezado="Tipo",
    )

    sincronizaciones = selector_alertas.sincronizaciones_por_cubeta(inicio, agrupar)
    g_sincronizaciones = grafica(
        "g-sincronizaciones",
        "columnas",
        "Sincronizaciones recibidas",
        etiquetas,
        [{"nombre": "Sincronizaciones", "tono": "s1", "valores": valores_por_cubeta(fechas, sincronizaciones, "total")}],
        titulos=titulos,
        subtitulo=f"Envíos de los dispositivos al servidor, por {unidad}.",
        icono="sync",
    )

    clientes = clientes_por_cubeta(inicio, agrupar)
    vinculaciones = vinculaciones_por_cubeta(inicio, agrupar)
    serie_clientes = valores_por_cubeta(fechas, clientes, "total")
    serie_vinculaciones = valores_por_cubeta(fechas, vinculaciones, "total")
    g_altas = grafica(
        "g-altas",
        "linea",
        "Altas en la plataforma",
        etiquetas,
        [
            {"nombre": "Clientes nuevos", "tono": "s1", "valores": serie_clientes},
            {"nombre": "Dispositivos vinculados", "tono": "s2", "valores": serie_vinculaciones},
        ],
        titulos=titulos,
        subtitulo=f"Cuentas creadas y tarjetas vinculadas, por {unidad}.",
        icono="person_add",
    )

    conteo = selector_alertas.conteo_alertas(consulta, inicio)
    resumen = resumen_dispositivos()
    return {
        "dias": dias,
        "periodos": PERIODOS,
        "desde": desde,
        "hasta": hoy,
        "kpi": {
            "clientes_nuevos": sum(serie_clientes),
            "vinculaciones": sum(serie_vinculaciones),
            "sincronizaciones": sum(valores_por_cubeta(fechas, sincronizaciones, "total")),
            "alertas": conteo["total"],
            "criticas": conteo["criticas"],
        },
        "partes": partes_de_dispositivos(resumen),
        "total_dispositivos": resumen["total"],
        "graficas": {
            "alertas": g_alertas,
            "tipos": g_tipos,
            "sincronizaciones": g_sincronizaciones,
            "altas": g_altas,
        },
    }


class MetricasView(OperadorRequeridoMixin, View):
    template_name = "gestion/metricas.html"

    def get(self, request):
        dias = periodo_valido(request.GET.get("dias"), PERIODO_DEFECTO)
        return render(request, self.template_name, construir(dias))
