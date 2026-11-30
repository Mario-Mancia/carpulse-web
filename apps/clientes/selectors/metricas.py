"""Altas de clientes agrupadas por periodo (Fase 7). Solo cifras."""
from django.db.models import Count
from django.db.models.functions import TruncDate, TruncMonth, TruncWeek

from apps.clientes.models import Cliente
from apps.core.series import MES, SEMANA, a_fecha


def clientes_entre(desde, hasta):
    """Cuántos clientes se registraron en [desde, hasta)."""
    return Cliente.objects.filter(creado_en__gte=desde, creado_en__lt=hasta).count()


def clientes_por_cubeta(desde, agrupar):
    funcion = TruncMonth if agrupar == MES else TruncWeek if agrupar == SEMANA else TruncDate
    filas = (
        Cliente.objects.filter(creado_en__gte=desde)
        .annotate(cubeta=funcion("creado_en"))
        .order_by()
        .values("cubeta")
        .annotate(total=Count("id"))
    )
    return {a_fecha(f["cubeta"]): f for f in filas}
