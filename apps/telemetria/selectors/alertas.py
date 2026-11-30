from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.telemetria.models import Alerta, Severidad, Sincronizacion, TipoAlerta


def _entero_o_none(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def filtrar(consulta, severidad="", tipo=""):
    nivel = _entero_o_none(severidad)
    if nivel in Severidad.values:
        consulta = consulta.filter(severidad=nivel)
    if tipo in TipoAlerta.values:
        consulta = consulta.filter(tipo=tipo)
    return consulta


def alertas_de_vehiculo(vehiculo, severidad="", tipo=""):
    return filtrar(Alerta.objects.filter(vehiculo=vehiculo), severidad, tipo)


def alertas_de_dispositivo(dispositivo, severidad="", tipo=""):
    return filtrar(Alerta.objects.filter(dispositivo=dispositivo), severidad, tipo)


def conteo_por_vehiculo(vehiculo_ids, dias=7):
    """{id_vehiculo: {"criticas": n, "advertencias": n}} de los últimos `dias` días."""
    desde = timezone.now() - timedelta(days=dias)
    filas = (
        Alerta.objects.filter(vehiculo_id__in=list(vehiculo_ids), ocurrida_en__gte=desde)
        .order_by()
        .values("vehiculo_id")
        .annotate(
            criticas=Count("id", filter=Q(severidad=Severidad.CRITICA)),
            advertencias=Count("id", filter=Q(severidad=Severidad.ADVERTENCIA)),
        )
    )
    return {f["vehiculo_id"]: {"criticas": f["criticas"], "advertencias": f["advertencias"]} for f in filas}


def conteo_de_vehiculo(vehiculo, dias=30):
    return conteo_por_vehiculo([vehiculo.pk], dias).get(vehiculo.pk, {"criticas": 0, "advertencias": 0})


def alertas_importantes(vehiculo, dias=7, limite=60):
    """Advertencias y críticas de los últimos `dias` días: primero las más graves y, entre iguales, las más recientes."""
    desde = timezone.now() - timedelta(days=dias)
    consulta = Alerta.objects.filter(vehiculo=vehiculo, ocurrida_en__gte=desde, severidad__gte=Severidad.ADVERTENCIA)
    return list(consulta.order_by("-severidad", "-ocurrida_en", "-id")[:limite])


def ultimas_por_tipo(vehiculo, tipos, limite=80):
    """{tipo: la alerta más reciente de ese tipo}: lo último que informó el dispositivo de cada cosa."""
    ultimas = {}
    consulta = Alerta.objects.filter(vehiculo=vehiculo, tipo__in=list(tipos)).order_by("-ocurrida_en", "-id")
    for alerta in consulta[:limite]:
        ultimas.setdefault(alerta.tipo, alerta)
    return ultimas


def actividad_de_dispositivo(dispositivo, dias=30):
    """Solo cifras (sin detalle de alertas): es lo que ve el operador."""
    ahora = timezone.now()
    alertas = Alerta.objects.filter(dispositivo=dispositivo, ocurrida_en__gte=ahora - timedelta(days=dias)).aggregate(
        total=Count("id"),
        criticas=Count("id", filter=Q(severidad=Severidad.CRITICA)),
        advertencias=Count("id", filter=Q(severidad=Severidad.ADVERTENCIA)),
    )
    sincronizaciones = Sincronizacion.objects.filter(
        dispositivo=dispositivo, recibida_en__gte=ahora - timedelta(hours=24)
    ).count()
    return {"dias": dias, "sincronizaciones_24h": sincronizaciones, **alertas}


def ultimas_sincronizaciones(dispositivo, limite=10):
    return Sincronizacion.objects.filter(dispositivo=dispositivo)[:limite]


def resumen_actividad():
    """Cifras globales de las últimas 24 horas para el panel de gestión."""
    desde = timezone.now() - timedelta(hours=24)
    alertas = Alerta.objects.filter(recibida_en__gte=desde).aggregate(
        alertas_24h=Count("id"), criticas_24h=Count("id", filter=Q(severidad=Severidad.CRITICA))
    )
    return {"sincronizaciones_24h": Sincronizacion.objects.filter(recibida_en__gte=desde).count(), **alertas}
