"""Vinculaciones de dispositivos agrupadas por periodo (Fase 7). Solo cifras."""
from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncDate, TruncMonth, TruncWeek
from django.utils import timezone

from apps.core.series import MES, SEMANA, a_fecha
from apps.dispositivos.models import Dispositivo


def vinculaciones_entre(desde, hasta):
    """Cuántos dispositivos se vincularon en [desde, hasta)."""
    return Dispositivo.objects.filter(vinculado_en__gte=desde, vinculado_en__lt=hasta).count()


def salud_de_flota(ahora=None):
    """Los dispositivos vinculados (sin bloquear) según cuándo se sincronizaron por última vez. Solo cifras."""
    ahora = ahora or timezone.now()
    hace_un_dia = ahora - timedelta(hours=24)
    hace_una_semana = ahora - timedelta(days=7)
    vinculados = Dispositivo.objects.filter(bloqueado=False, cliente__isnull=False)
    return vinculados.aggregate(
        total=Count("id"),
        activos=Count("id", filter=Q(ultima_sincronizacion__gte=hace_un_dia)),
        atrasados=Count("id", filter=Q(ultima_sincronizacion__lt=hace_un_dia, ultima_sincronizacion__gte=hace_una_semana)),
        inactivos=Count("id", filter=Q(ultima_sincronizacion__lt=hace_una_semana)),
        nunca=Count("id", filter=Q(ultima_sincronizacion__isnull=True)),
    )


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
