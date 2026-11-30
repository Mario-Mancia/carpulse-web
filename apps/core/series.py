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
TONOS = ("s1", "s2", "s3", "s4", "s5", "critica", "advertencia", "info", "neutro")
TONOS_DONA = ("s1", "s2", "s3", "s4", "s5")  # los trozos de una dona; lo que sobra se junta en "Otras" (neutro)
MAXIMO_TROZOS_DONA = len(TONOS_DONA)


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


def ayuda(que_ves="", como_leerlo="", para_ti=""):
    """Los tres textos que explican una gráfica en palabras sencillas (None si no hay ninguno)."""
    textos = {"que_ves": que_ves, "como_leerlo": como_leerlo, "para_ti": para_ti}
    return textos if any(textos.values()) else None


def grafica(id_, tipo, titulo, etiquetas, series, *, titulos=None, subtitulo="", icono="bar_chart",
            encabezado="Periodo", prefijo="", sufijo="", decimales=0, descripcion="", ayuda=None):
    """Datos de una gráfica.

    tipo: "columnas" (apiladas si hay varias series), "barras" (horizontales), "linea" o "dona".
    series: [{"nombre": str, "tono": uno de TONOS, "valores": [números]}].
    ayuda: opcional, el resultado de ayuda(): qué se ve, cómo leerlo y qué significa para la persona.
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
        "ayuda": ayuda,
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


def dona(id_, titulo, partes, *, unidad="alertas", encabezado="Tipo", subtitulo="", icono="donut_large",
         descripcion="", ayuda=None):
    """Gráfica de dona: un todo repartido en trozos.

    partes: [(nombre, cantidad)] o [(nombre, cantidad, tono)] de mayor a menor. Los primeros MAXIMO_TROZOS_DONA llevan
    su propio color (el tono indicado o uno por orden) y el resto se junta en "Otras". Cada trozo trae también su
    porcentaje (la lista de al lado de la dona lo muestra).
    """
    elementos = [(p[0], float(p[1] or 0), p[2] if len(p) > 2 else None) for p in partes if p[1]]
    principales = elementos[:MAXIMO_TROZOS_DONA]
    nombres = [e[0] for e in principales]
    valores = [e[1] for e in principales]
    tonos = [e[2] or TONOS_DONA[i] for i, e in enumerate(principales)]
    resto = sum(e[1] for e in elementos[MAXIMO_TROZOS_DONA:])
    if resto:
        nombres.append("Otras")
        valores.append(resto)
        tonos.append("neutro")
    total = sum(valores)
    g = grafica(
        id_, "dona", titulo, nombres,
        [{"nombre": unidad.capitalize(), "tono": "s1", "valores": valores}],
        subtitulo=subtitulo, icono=icono, encabezado=encabezado, descripcion=descripcion, ayuda=ayuda,
    )
    trozos = [
        {
            "nombre": nombre,
            "valor": valor,
            "texto": numero_texto(valor),
            "tono": tono,
            "pct": round(valor * 100 / total) if total else 0,
        }
        for nombre, valor, tono in zip(nombres, valores, tonos)
    ]
    g["partes"] = trozos
    g["total_texto"] = numero_texto(total)
    g["datos"]["partes"] = trozos
    g["datos"]["centro"] = {"valor": numero_texto(total), "texto": unidad}
    g["tabla"] = {
        "cabeceras": [encabezado, unidad.capitalize(), "Porcentaje"],
        "filas": [[t["nombre"], t["texto"], f"{t['pct']}%"] for t in trozos],
    }
    return g
