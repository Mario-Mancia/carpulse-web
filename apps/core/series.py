"""Series de tiempo y datos de gráficas (Fase 7).

Solo funciones puras: agrupan fechas en días, semanas (lunes) o meses, rellenan los huecos con cero y arman
el diccionario que consumen la plantilla `components/grafica.html` y `static/js/graficas.js`.
"""
from datetime import date, datetime, time, timedelta

from django.utils import timezone

PERIODOS = (30, 90, 365)
DIA = "dia"
SEMANA = "semana"
MES = "mes"
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
TONOS = ("s1", "s2", "critica", "advertencia", "info", "neutro")


def periodo_valido(valor, defecto):
    """Los días del periodo pedido (?dias=...); si no es uno de los permitidos, `defecto`."""
    try:
        dias = int(valor)
    except (TypeError, ValueError):
        return defecto
    return dias if dias in PERIODOS else defecto


def agrupar_para(dias):
    if dias <= 30:
        return DIA
    if dias <= 90:
        return SEMANA
    return MES


def desde_para(dias, hoy=None):
    """Primer día del periodo (el periodo incluye hoy)."""
    return (hoy or timezone.localdate()) - timedelta(days=dias - 1)


def inicio_de(fecha):
    """Medianoche de `fecha` en la zona horaria del proyecto (para filtrar campos con hora)."""
    return timezone.make_aware(datetime.combine(fecha, time.min))


def a_fecha(valor):
    """Fecha local de un date o datetime (los datetime con zona se pasan a la zona del proyecto)."""
    if isinstance(valor, datetime):
        if timezone.is_aware(valor):
            valor = timezone.localtime(valor)
        return valor.date()
    return valor


def cubeta_de(fecha, agrupar):
    if agrupar == SEMANA:
        return fecha - timedelta(days=fecha.weekday())
    if agrupar == MES:
        return fecha.replace(day=1)
    return fecha


def cubetas(desde, hasta, agrupar):
    """Inicio de cada día, semana o mes que toca el rango [desde, hasta]."""
    actual = cubeta_de(desde, agrupar)
    lista = []
    while actual <= hasta:
        lista.append(actual)
        if agrupar == DIA:
            actual += timedelta(days=1)
        elif agrupar == SEMANA:
            actual += timedelta(days=7)
        else:
            actual = (actual.replace(day=28) + timedelta(days=4)).replace(day=1)
    return lista


def etiqueta_corta(fecha, agrupar):
    if agrupar == MES:
        return f"{MESES[fecha.month - 1]} {fecha:%y}"
    return f"{fecha.day} {MESES[fecha.month - 1]}"


def etiqueta_larga(fecha, agrupar):
    if agrupar == MES:
        return f"{MESES[fecha.month - 1]} {fecha.year}"
    if agrupar == SEMANA:
        return f"Semana del {fecha.day} {MESES[fecha.month - 1]} {fecha.year}"
    return f"{fecha.day} {MESES[fecha.month - 1]} {fecha.year}"


def numero_texto(valor, decimales=0, prefijo="", sufijo=""):
    """1234.5 -> '1 234.5' (espacio para los miles, como en el resto de la plataforma)."""
    texto = f"{float(valor):,.{decimales}f}".replace(",", " ")
    return f"{prefijo}{texto}{' ' + sufijo if sufijo else ''}"


def valores_por_cubeta(fechas, por_cubeta, campo):
    """[por_cubeta[f][campo] o 0 para cada f]: rellena con cero los periodos sin datos."""
    return [(por_cubeta.get(f) or {}).get(campo, 0) or 0 for f in fechas]


def grafica(id_, tipo, titulo, etiquetas, series, *, titulos=None, subtitulo="", icono="bar_chart",
            encabezado="Periodo", prefijo="", sufijo="", decimales=0, descripcion=""):
    """Datos de una gráfica.

    tipo: "columnas" (apiladas si hay varias series), "barras" (horizontales) o "linea".
    series: [{"nombre": str, "tono": uno de TONOS, "valores": [números]}].
    """
    titulos = list(titulos or etiquetas)
    listas = []
    for s in series:
        assert s["tono"] in TONOS, s["tono"]
        valores = [float(v or 0) for v in s["valores"]]
        assert len(valores) == len(etiquetas), (id_, s["nombre"])
        listas.append(
            {
                "nombre": s["nombre"],
                "tono": s["tono"],
                "valores": valores,
                "textos": [numero_texto(v, decimales, prefijo, sufijo) for v in valores],
            }
        )
    vacia = not etiquetas or not any(v for s in listas for v in s["valores"])
    return {
        "id": id_,
        "id_datos": f"{id_}-datos",
        "tipo": tipo,
        "titulo": titulo,
        "subtitulo": subtitulo,
        "icono": icono,
        "descripcion": descripcion or titulo,
        "vacia": vacia,
        "series": listas,
        "tabla": {
            "cabeceras": [encabezado, *[s["nombre"] for s in listas]],
            "filas": [[titulos[i], *[s["textos"][i] for s in listas]] for i in range(len(etiquetas))],
        },
        "datos": {
            "tipo": tipo,
            "etiquetas": list(etiquetas),
            "titulos": titulos,
            "series": listas,
            "prefijo": prefijo,
            "decimales": decimales,
        },
    }
