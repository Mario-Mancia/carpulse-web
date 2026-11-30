"""Cómo se convierten los datos de la plataforma en JSON para la app."""
import datetime
import decimal
import enum

from django.core.paginator import Paginator
from django.http import JsonResponse
from django.utils import timezone
from django.utils.functional import Promise

POR_PAGINA = 25
POR_PAGINA_MAXIMA = 50


def fecha_hora(valor):
    """Fecha y hora con zona horaria (ISO 8601), en la hora local de la plataforma."""
    if valor is None:
        return None
    if timezone.is_aware(valor):
        valor = timezone.localtime(valor)
    return valor.isoformat()


def a_json(valor):
    """Normaliza listas, diccionarios, tuplas con nombre, fechas y decimales para poder enviarlos como JSON."""
    if isinstance(valor, dict):
        return {str(clave): a_json(item) for clave, item in valor.items()}
    if hasattr(valor, "_asdict"):
        return a_json(valor._asdict())
    if isinstance(valor, (list, tuple, set)):
        return [a_json(item) for item in valor]
    if isinstance(valor, datetime.datetime):
        return fecha_hora(valor)
    if isinstance(valor, datetime.date):
        return valor.isoformat()
    if isinstance(valor, decimal.Decimal):
        return str(valor)
    if isinstance(valor, enum.Enum):
        return valor.value
    if isinstance(valor, Promise):
        return str(valor)
    return valor


def responder(datos, estado=200):
    return JsonResponse(a_json(datos), status=estado, json_dumps_params={"ensure_ascii": False})


def pagina_de(request, consulta, serializar, *, por_pagina=POR_PAGINA, preparar=None):
    """Una página de resultados: {"resultados", "total", "pagina", "paginas", "hay_mas"}.

    `preparar` recibe la lista de la página antes de serializarla (para agregar textos con una sola pasada).
    """
    try:
        por_pagina = min(max(int(request.GET.get("por_pagina") or por_pagina), 1), POR_PAGINA_MAXIMA)
    except (TypeError, ValueError):
        por_pagina = POR_PAGINA
    paginador = Paginator(consulta, por_pagina)
    pagina = paginador.get_page(request.GET.get("pagina"))
    elementos = list(pagina.object_list)
    if preparar is not None:
        elementos = preparar(elementos)
    return {
        "resultados": [serializar(elemento) for elemento in elementos],
        "total": paginador.count,
        "pagina": pagina.number,
        "paginas": paginador.num_pages,
        "hay_mas": pagina.has_next(),
    }
