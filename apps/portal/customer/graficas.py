"""Gráficas de alertas del vehículo: las comparten el resumen y las métricas (Fase 7 y 9.5)."""
from apps.core.series import (
    ayuda,
    cubetas,
    dona,
    etiqueta_corta,
    etiqueta_larga,
    grafica,
    valores_por_cubeta,
)
from apps.telemetria.models import Alerta, TipoAlerta
from apps.telemetria.selectors import metricas as selector_alertas

NOMBRE_CUBETA = {"dia": "día", "semana": "semana", "mes": "mes"}
MAXIMO_TIPOS = 8


def _veces(n):
    return "1 vez" if n == 1 else f"{n} veces"


def alertas_en_el_tiempo(vehiculo, desde, hoy, agrupar, inicio):
    """Columnas: alertas por día, semana o mes, separadas por gravedad."""
    fechas = cubetas(desde, hoy, agrupar)
    por_cubeta = selector_alertas.alertas_por_cubeta(Alerta.objects.filter(vehiculo=vehiculo), inicio, agrupar)
    criticas = valores_por_cubeta(fechas, por_cubeta, "criticas")
    advertencias = valores_por_cubeta(fechas, por_cubeta, "advertencias")
    informativas = valores_por_cubeta(fechas, por_cubeta, "informativas")
    totales = [c + a + i for c, a, i in zip(criticas, advertencias, informativas)]
    unidad = NOMBRE_CUBETA[agrupar]
    if not any(totales):
        para_ti = "En este periodo no hubo alertas. Tu vehículo estuvo tranquilo."
    else:
        mayor = totales.index(max(totales))
        para_ti = (
            f"Hubo {sum(totales)} alertas, {sum(criticas)} de ellas críticas. "
            f"Lo más movido fue: {etiqueta_larga(fechas[mayor], agrupar)} ({max(totales)})."
        )
    return grafica(
        "g-alertas",
        "columnas",
        "Alertas en el tiempo",
        [etiqueta_corta(f, agrupar) for f in fechas],
        [
            {"nombre": "Críticas", "tono": "critica", "valores": criticas},
            {"nombre": "Advertencias", "tono": "advertencia", "valores": advertencias},
            {"nombre": "Informativas", "tono": "info", "valores": informativas},
        ],
        titulos=[etiqueta_larga(f, agrupar) for f in fechas],
        subtitulo=f"Los avisos que mandó tu dispositivo, por {unidad}.",
        icono="notifications",
        descripcion="Alertas por periodo, separadas por gravedad",
        ayuda=ayuda(
            f"Columnas con las alertas de cada {unidad}. El color dice qué tan grave fue cada una.",
            "Una columna alta significa más avisos ese día. Rojo: críticas. Amarillo: advertencias. Azul: informativas. "
            "Pasa el cursor o toca una columna para ver el detalle.",
            para_ti,
        ),
    )


def tipos_de_alerta(vehiculo, inicio, periodo_texto):
    """Dona: qué tipos de alerta se repitieron más."""
    tipos = selector_alertas.alertas_por_tipo(Alerta.objects.filter(vehiculo=vehiculo), inicio)
    partes = [(TipoAlerta(codigo).label, cantidad) for codigo, cantidad in tipos]
    total = sum(cantidad for _, cantidad in partes)
    if not total:
        para_ti = f"No hubo alertas {periodo_texto}: no hay nada que repetir."
    else:
        nombre, cantidad = partes[0]
        para_ti = (
            f"Lo que más se repitió fue «{nombre}»: {_veces(cantidad)} de {total} "
            f"({round(cantidad * 100 / total)}%). Si un aviso se repite mucho, vale la pena revisarlo en el taller."
        )
    return dona(
        "g-tipos",
        "Qué alertas se repiten más",
        partes,
        unidad="alertas",
        encabezado="Tipo",
        subtitulo=f"Cómo se reparten las alertas {periodo_texto}.",
        icono="donut_large",
        descripcion="Reparto de las alertas por tipo",
        ayuda=ayuda(
            "Un círculo dividido en partes: cada parte es un tipo de alerta.",
            "Mientras más grande es la parte, más veces avisó tu vehículo de ese tema. "
            "El número del centro es el total de alertas.",
            para_ti,
        ),
    )
