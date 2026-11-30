"""Cifras agrupadas para las gráficas de métricas (Fase 7). Solo agregados: nada de detalle de alertas."""
from django.db.models import Count, Q
from django.db.models.functions import TruncDate, TruncMonth, TruncWeek

from apps.core.series import MES, SEMANA, a_fecha
from apps.telemetria.models import Alerta, Severidad, Sincronizacion


def _truncar(campo, agrupar):
    if agrupar == MES:
        return TruncMonth(campo)
    if agrupar == SEMANA:
        return TruncWeek(campo)
    return TruncDate(campo)


def _por_severidad():
    return {
        "total": Count("id"),
        "criticas": Count("id", filter=Q(severidad=Severidad.CRITICA)),
        "advertencias": Count("id", filter=Q(severidad=Severidad.ADVERTENCIA)),
        "informativas": Count("id", filter=Q(severidad=Severidad.INFORMATIVA)),
    }


def alertas_por_cubeta(consulta, desde, agrupar):
    """{inicio_de_cubeta: {"total", "criticas", "advertencias", "informativas"}} desde `desde` (datetime)."""
    filas = (
        consulta.filter(ocurrida_en__gte=desde)
        .annotate(cubeta=_truncar("ocurrida_en", agrupar))
        .order_by()
        .values("cubeta")
        .annotate(**_por_severidad())
    )
    return {a_fecha(f["cubeta"]): f for f in filas}


def alertas_por_tipo(consulta, desde):
    """[(codigo_de_tipo, cantidad)] de mayor a menor."""
    filas = (
        consulta.filter(ocurrida_en__gte=desde)
        .order_by()
        .values("tipo")
        .annotate(cantidad=Count("id"))
        .order_by("-cantidad", "tipo")
    )
    return [(f["tipo"], f["cantidad"]) for f in filas]


def conteo_alertas(consulta, desde):
    return consulta.filter(ocurrida_en__gte=desde).order_by().aggregate(**_por_severidad())


def conteo_entre(consulta, desde, hasta):
    """Como conteo_alertas, pero solo del rango [desde, hasta): sirve para comparar con el periodo anterior."""
    return consulta.filter(ocurrida_en__gte=desde, ocurrida_en__lt=hasta).order_by().aggregate(**_por_severidad())


def sincronizaciones_entre(desde, hasta):
    return Sincronizacion.objects.filter(recibida_en__gte=desde, recibida_en__lt=hasta).count()


def alertas_globales():
    return Alerta.objects.all()


def sincronizaciones_por_cubeta(desde, agrupar):
    filas = (
        Sincronizacion.objects.filter(recibida_en__gte=desde)
        .annotate(cubeta=_truncar("recibida_en", agrupar))
        .order_by()
        .values("cubeta")
        .annotate(total=Count("id"))
    )
    return {a_fecha(f["cubeta"]): f for f in filas}
