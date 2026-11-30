"""Series del control del vehículo para las gráficas de métricas (Fase 7)."""
from django.db.models import Sum
from django.db.models.functions import TruncMonth

from apps.control.models import Mantenimiento, Recarga
from apps.control.selectors.control import consumo
from apps.core.series import a_fecha


def gasto_por_mes(vehiculo, desde):
    """({mes: gasto en combustible}, {mes: gasto en servicios}) desde la fecha `desde` (date)."""
    def sumar(modelo):
        filas = (
            modelo.objects.filter(vehiculo=vehiculo, fecha__gte=desde)
            .annotate(mes=TruncMonth("fecha"))
            .order_by()
            .values("mes")
            .annotate(total=Sum("costo"))
        )
        return {a_fecha(f["mes"]): float(f["total"] or 0) for f in filas}

    return sumar(Recarga), sumar(Mantenimiento)


def tramos_desde(vehiculo, desde):
    """Tramos de rendimiento (entre tanques llenos) que cierran desde `desde`, de más antiguo a más reciente."""
    tramos = [t for t in consumo(vehiculo).tramos if t.recarga.fecha >= desde]
    return sorted(tramos, key=lambda t: (t.recarga.fecha, t.recarga.kilometraje, t.recarga.id))


def puntos_kilometraje(vehiculo, desde):
    """[(fecha, km)] con el kilometraje que fueron registrando los servicios, las recargas y el dispositivo.

    El kilometraje nunca baja: cada punto es el mayor valor visto hasta esa fecha.
    """
    registros = [(f, km) for f, km in Recarga.objects.filter(vehiculo=vehiculo, fecha__gte=desde).values_list("fecha", "kilometraje")]
    registros += list(
        Mantenimiento.objects.filter(vehiculo=vehiculo, fecha__gte=desde).values_list("fecha", "kilometraje")
    )
    if vehiculo.odometro_km is not None and vehiculo.odometro_en is not None:
        fecha = a_fecha(vehiculo.odometro_en)
        if fecha >= desde:
            registros.append((fecha, vehiculo.odometro_km))
    registros.sort()
    puntos, maximo = [], 0
    for fecha, km in registros:
        maximo = max(maximo, km)
        if puntos and puntos[-1][0] == fecha:
            puntos[-1] = (fecha, maximo)
        else:
            puntos.append((fecha, maximo))
    return puntos
