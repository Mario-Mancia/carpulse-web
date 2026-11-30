"""Métricas de la plataforma (Fase 7 y 9.5): solo cifras agrupadas, sin detalle de ningún cliente.

Además de las gráficas, compara cada cifra con el periodo anterior de la misma duración y arma una "lectura rápida"
con lo que conviene mirar primero. La pantalla se puede exportar a PDF con la impresión del navegador.
"""
from datetime import timedelta

from django.shortcuts import render
from django.utils import timezone
from django.views import View

from apps.clientes.selectors.metricas import clientes_entre, clientes_por_cubeta
from apps.core.series import (
    agrupar_para,
    ayuda,
    cubetas,
    desde_para,
    dona,
    etiqueta_corta,
    etiqueta_larga,
    grafica,
    inicio_de,
    periodo_valido,
    valores_por_cubeta,
)
from apps.dispositivos.selectors.dispositivos import resumen_dispositivos
from apps.dispositivos.selectors.metricas import salud_de_flota, vinculaciones_entre, vinculaciones_por_cubeta
from apps.portal.mixins import OperadorRequeridoMixin
from apps.telemetria.models import TipoAlerta
from apps.telemetria.selectors import metricas as selector_alertas
from apps.tickets.selectors import tickets as selector_tickets

PERIODO_DEFECTO = 30
PERIODOS = ((30, "30 días"), (90, "90 días"), (365, "12 meses"))
NOMBRE_CUBETA = {"dia": "día", "semana": "semana", "mes": "mes"}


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


def comparar(actual, previo, sube_es_bueno=None):
    """Compara una cifra con la del periodo anterior.

    sentido: "sube", "baja", "igual" o "nuevo" (antes era cero). clase: "bueno", "malo" o "neutro" según
    si subir es bueno (altas, sincronizaciones) o malo (alertas). `texto` empieza en minúscula para poder
    usarse dentro de una frase.
    """
    if previo == 0 and actual == 0:
        sentido, cambio = "igual", 0
    elif previo == 0:
        sentido, cambio = "nuevo", None
    elif actual == previo:
        sentido, cambio = "igual", 0
    else:
        sentido = "sube" if actual > previo else "baja"
        cambio = round((actual - previo) * 100 / previo) or (1 if actual > previo else -1)
    if sentido == "igual" or sube_es_bueno is None:
        clase = "neutro"
    else:
        clase = "bueno" if (sentido in ("sube", "nuevo")) == sube_es_bueno else "malo"
    if sentido == "igual":
        texto = "sin movimiento en ninguno de los dos periodos" if not actual else "igual que el periodo anterior"
    elif sentido == "nuevo":
        texto = "antes no hubo ninguno"
    elif sentido == "sube":
        texto = f"{cambio}% más que el periodo anterior (antes: {previo})"
    else:
        texto = f"{abs(cambio)}% menos que el periodo anterior (antes: {previo})"
    return {
        "actual": actual,
        "previo": previo,
        "cambio": cambio,
        "sentido": sentido,
        "clase": clase,
        "texto": texto,
        "icono": "arrow_upward" if sentido in ("sube", "nuevo") else "arrow_downward" if sentido == "baja" else "remove",
    }


def lectura_rapida(comparativas, flota, soporte):
    """Frases cortas con lo que conviene mirar primero."""
    frases = []
    criticas = comparativas["criticas"]
    if criticas["actual"] or criticas["previo"]:
        frases.append(f"Alertas críticas: {criticas['actual']} en este periodo, {criticas['texto']}.")
    problemas = flota["inactivos"] + flota["nunca"]
    if problemas:
        frases.append(
            f"{problemas} de {flota['total']} dispositivos vinculados llevan más de 7 días sin sincronizar "
            "o nunca lo han hecho: conviene revisarlos."
        )
    elif flota["total"]:
        frases.append("Todos los dispositivos vinculados se sincronizaron en la última semana.")
    if soporte["sin_asignar"]:
        n = soporte["sin_asignar"]
        frases.append(f"Hay {n} {'ticket' if n == 1 else 'tickets'} de soporte sin responsable.")
    for clave, etiqueta in (
        ("alertas", "Alertas en total"),
        ("sincronizaciones", "Sincronizaciones"),
        ("clientes", "Clientes nuevos"),
        ("vinculaciones", "Dispositivos vinculados"),
    ):
        c = comparativas[clave]
        if c["actual"] or c["previo"]:
            frases.append(f"{etiqueta}: {c['actual']}, {c['texto']}.")
    return frases or ["Todavía no hay movimiento en este periodo."]


def construir(dias, hoy=None):
    hoy = hoy or timezone.localdate()
    desde = desde_para(dias, hoy)
    agrupar = agrupar_para(dias)
    inicio = inicio_de(desde)
    fin = inicio_de(hoy + timedelta(days=1))
    inicio_previo = inicio_de(desde - timedelta(days=dias))
    fechas = cubetas(desde, hoy, agrupar)
    etiquetas = [etiqueta_corta(f, agrupar) for f in fechas]
    titulos = [etiqueta_larga(f, agrupar) for f in fechas]
    unidad = NOMBRE_CUBETA[agrupar]

    consulta = selector_alertas.alertas_globales()
    alertas = selector_alertas.alertas_por_cubeta(consulta, inicio, agrupar)
    conteo = selector_alertas.conteo_alertas(consulta, inicio)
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
        ayuda=ayuda(para_ti=f"{conteo['total']} alertas en el periodo: {conteo['criticas']} críticas y {conteo['advertencias']} advertencias."),
    )

    tipos = selector_alertas.alertas_por_tipo(consulta, inicio)
    partes_tipos = [(TipoAlerta(codigo).label, cantidad) for codigo, cantidad in tipos]
    if partes_tipos:
        nombre, cantidad = partes_tipos[0]
        para_ti = f"El tipo más frecuente es «{nombre}» ({cantidad} de {conteo['total']})."
    else:
        para_ti = "No llegaron alertas en este periodo."
    g_tipos = dona(
        "g-tipos",
        "Tipos de alerta más frecuentes",
        partes_tipos,
        unidad="alertas",
        encabezado="Tipo",
        subtitulo="Cómo se reparten las alertas del periodo.",
        icono="donut_large",
        ayuda=ayuda(para_ti=para_ti),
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

    flota = salud_de_flota()
    g_flota = dona(
        "g-flota",
        "Salud de los dispositivos vinculados",
        [
            ("Sincronizaron en las últimas 24 h", flota["activos"], "s1"),
            ("Entre 1 y 7 días sin sincronizar", flota["atrasados"], "s5"),
            ("Más de 7 días sin sincronizar", flota["inactivos"], "s2"),
            ("Nunca se han sincronizado", flota["nunca"], "neutro"),
        ],
        unidad="dispositivos",
        encabezado="Estado",
        subtitulo=f"Los {flota['total']} dispositivos vinculados y sin bloquear, según su última sincronización.",
        icono="memory",
        ayuda=ayuda(para_ti="Los dispositivos con más de 7 días sin sincronizar son los primeros que conviene revisar."),
    )

    comparativas = {
        "alertas": comparar(
            selector_alertas.conteo_entre(consulta, inicio, fin)["total"],
            selector_alertas.conteo_entre(consulta, inicio_previo, inicio)["total"],
            sube_es_bueno=False,
        ),
        "criticas": comparar(
            selector_alertas.conteo_entre(consulta, inicio, fin)["criticas"],
            selector_alertas.conteo_entre(consulta, inicio_previo, inicio)["criticas"],
            sube_es_bueno=False,
        ),
        "sincronizaciones": comparar(
            selector_alertas.sincronizaciones_entre(inicio, fin),
            selector_alertas.sincronizaciones_entre(inicio_previo, inicio),
            sube_es_bueno=True,
        ),
        "clientes": comparar(clientes_entre(inicio, fin), clientes_entre(inicio_previo, inicio), sube_es_bueno=True),
        "vinculaciones": comparar(
            vinculaciones_entre(inicio, fin), vinculaciones_entre(inicio_previo, inicio), sube_es_bueno=True
        ),
    }

    resumen = resumen_dispositivos()
    tickets = selector_tickets.resumen_gestion()
    opinion = selector_tickets.retroalimentacion()
    soporte = {
        "sin_asignar": tickets["sin_asignar"],
        "abiertos": tickets["abiertos"],
        "en_proceso": tickets["en_proceso"],
        "esperando": tickets["esperando"],
        "calificados": opinion["total"],
        "promedio": opinion["promedio_texto"],
        "satisfechos": opinion["satisfechos_texto"],
    }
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
        "tarjetas": [
            {"etiqueta": "Clientes nuevos", "icono": "person_add", "c": comparativas["clientes"]},
            {"etiqueta": "Dispositivos vinculados", "icono": "link", "c": comparativas["vinculaciones"]},
            {"etiqueta": "Sincronizaciones", "icono": "sync", "c": comparativas["sincronizaciones"]},
            {"etiqueta": "Alertas críticas", "icono": "error", "c": comparativas["criticas"], "peligro": bool(comparativas["criticas"]["actual"])},
        ],
        "comparativas": comparativas,
        "lectura": lectura_rapida(comparativas, flota, soporte),
        "flota": flota,
        "soporte": soporte,
        "partes": partes_de_dispositivos(resumen),
        "total_dispositivos": resumen["total"],
        "graficas": {
            "alertas": g_alertas,
            "tipos": g_tipos,
            "sincronizaciones": g_sincronizaciones,
            "altas": g_altas,
            "flota": g_flota,
        },
    }


class MetricasView(OperadorRequeridoMixin, View):
    template_name = "gestion/metricas.html"

    def get(self, request):
        dias = periodo_valido(request.GET.get("dias"), PERIODO_DEFECTO)
        return render(request, self.template_name, construir(dias))
