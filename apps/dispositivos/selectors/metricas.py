"""Vinculaciones de dispositivos agrupadas por periodo (Fase 7). Solo cifras."""
from django.db.models import Count
from django.db.models.functions import TruncDate, TruncMonth, TruncWeek

from apps.core.series import MES, SEMANA, a_fecha
from apps.dispositivos.models import Dispositivo


def vinculaciones_por_cubeta(desde, agrupar):
    funcion = TruncMonth if agrupar == MES else TruncWeek if agrupar == SEMANA else TruncDate
    filas = (
        Dispositivo.objects.filter(vinculado_en__gte=desde)
        .annotate(cubeta=funcion("vinculado_en"))
        .order_by()
        .values("cubeta")
        .annotate(total=Count("id"))
    )
    return {a_fecha(f["cubeta"]): f for f in filas}
