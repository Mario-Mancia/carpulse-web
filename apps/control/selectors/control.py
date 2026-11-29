"""Consultas del control del vehículo: historial, estado de los recordatorios, rendimiento y gastos."""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.db.models import Max, Sum
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio, TipoMantenimiento

UMBRAL_PROXIMO = 0.1   # "próximo" cuando falta el 10% del intervalo...
MINIMO_KM_PROXIMO = 200  # ...pero al menos 200 km
MINIMO_DIAS_PROXIMO = 7  # ...o 7 días

ETIQUETAS_ESTADO = {
    "vencido": "Vencido",
    "proximo": "Próximo",
    "al_dia": "Al día",
    "sin_registro": "Sin servicio registrado",
    "pausado": "Pausado",
}
CLASES_ESTADO = {
    "vencido": "danger",
    "proximo": "warning",
    "al_dia": "success",
    "sin_registro": "secondary",
    "pausado": "secondary",
}
ORDEN_ESTADO = {"vencido": 0, "proximo": 1, "sin_registro": 2, "al_dia": 3, "pausado": 4}

VIGENCIA_ODOMETRO = timedelta(days=7)  # el km del dispositivo vale mientras sea así de reciente
ORIGEN_DISPOSITIVO = "dispositivo"
ORIGEN_MANUAL = "manual"


def mantenimientos_de(vehiculo, tipo=""):
    consulta = Mantenimiento.objects.filter(vehiculo=vehiculo)
    if tipo in TipoMantenimiento.values:
        consulta = consulta.filter(tipo=tipo)
    return consulta


def recargas_de(vehiculo):
    return Recarga.objects.filter(vehiculo=vehiculo)


@dataclass
class Kilometraje:
    """Kilometraje conocido del vehículo y de dónde sale ("dispositivo", "manual" o "" si no hay datos)."""

    km: int = None
    origen: str = ""
    actualizado_en: object = None
    dispositivo_obsoleto: bool = False  # el dispositivo llegó a reportarlo, pero hace más de 7 días


def odometro_vigente(vehiculo, ahora=None):
    """El kilometraje que reportó el dispositivo, si es de los últimos 7 días; si no, None."""
    if vehiculo.odometro_km is None or vehiculo.odometro_en is None:
        return None
    ahora = ahora or timezone.now()
    return vehiculo.odometro_km if ahora - vehiculo.odometro_en <= VIGENCIA_ODOMETRO else None


def kilometraje(vehiculo, ahora=None):
    """El kilometraje del dispositivo mientras sea reciente; si no, el mayor de los registros manuales."""
    vigente = odometro_vigente(vehiculo, ahora)
    if vigente is not None:
        return Kilometraje(vigente, ORIGEN_DISPOSITIVO, vehiculo.odometro_en)
    de_servicios = Mantenimiento.objects.filter(vehiculo=vehiculo).aggregate(m=Max("kilometraje"))["m"]
    de_recargas = Recarga.objects.filter(vehiculo=vehiculo).aggregate(m=Max("kilometraje"))["m"]
    valores = [v for v in (de_servicios, de_recargas) if v is not None]
    obsoleto = vehiculo.odometro_km is not None
    if not valores:
        return Kilometraje(dispositivo_obsoleto=obsoleto)
    return Kilometraje(max(valores), ORIGEN_MANUAL, dispositivo_obsoleto=obsoleto)


def kilometraje_actual(vehiculo, ahora=None):
    """Kilómetros actuales (del dispositivo si es reciente, si no el mayor registrado a mano); None si no hay datos."""
    return kilometraje(vehiculo, ahora).km


# ---------- Recordatorios ----------

@dataclass
class EstadoRecordatorio:
    recordatorio: Recordatorio
    estado: str
    ultimo: Mantenimiento = None
    proximo_km: int = None
    proximo_fecha: object = None
    restante_km: int = None
    restante_dias: int = None

    @property
    def etiqueta(self):
        return ETIQUETAS_ESTADO[self.estado]

    @property
    def clase(self):
        return CLASES_ESTADO[self.estado]


def _ultimos_por_tipo(vehiculo, tipos):
    ultimos = {}
    consulta = Mantenimiento.objects.filter(vehiculo=vehiculo, tipo__in=tipos).order_by("-fecha", "-kilometraje", "-id")
    for mantenimiento in consulta:
        ultimos.setdefault(mantenimiento.tipo, mantenimiento)
    return ultimos


def _calcular(recordatorio, ultimo, km_actual, hoy):
    if not recordatorio.activo:
        return EstadoRecordatorio(recordatorio, "pausado", ultimo)
    if ultimo is None:
        return EstadoRecordatorio(recordatorio, "sin_registro")
    km_actual = max(km_actual or 0, ultimo.kilometraje)
    proximo_km = ultimo.kilometraje + recordatorio.cada_km if recordatorio.cada_km else None
    proximo_fecha = ultimo.fecha + timedelta(days=recordatorio.cada_dias) if recordatorio.cada_dias else None
    restante_km = proximo_km - km_actual if proximo_km is not None else None
    restante_dias = (proximo_fecha - hoy).days if proximo_fecha is not None else None

    vencido = (restante_km is not None and restante_km <= 0) or (restante_dias is not None and restante_dias < 0)
    cerca = (
        restante_km is not None and restante_km <= max(recordatorio.cada_km * UMBRAL_PROXIMO, MINIMO_KM_PROXIMO)
    ) or (
        restante_dias is not None
        and restante_dias <= max(MINIMO_DIAS_PROXIMO, int(recordatorio.cada_dias * UMBRAL_PROXIMO))
    )
    estado = "vencido" if vencido else "proximo" if cerca else "al_dia"
    return EstadoRecordatorio(recordatorio, estado, ultimo, proximo_km, proximo_fecha, restante_km, restante_dias)


def estados_recordatorios(vehiculo, hoy=None):
    """Estado de cada recordatorio del vehículo, de lo más urgente a lo menos."""
    hoy = hoy or timezone.localdate()
    recordatorios = list(Recordatorio.objects.filter(vehiculo=vehiculo))
    if not recordatorios:
        return []
    ultimos = _ultimos_por_tipo(vehiculo, {r.tipo for r in recordatorios})
    km_actual = kilometraje_actual(vehiculo)
    estados = [_calcular(r, ultimos.get(r.tipo), km_actual, hoy) for r in recordatorios]
    estados.sort(key=lambda e: (ORDEN_ESTADO[e.estado], e.recordatorio.get_tipo_display()))
    return estados


# ---------- Rendimiento ----------

@dataclass
class Tramo:
    """Entre dos tanques llenos: lo recorrido y lo consumido."""

    recarga: Recarga  # la recarga que cierra el tramo
    km: int
    litros: Decimal


@dataclass
class ResumenConsumo:
    tramos: list

    @property
    def km_total(self):
        return sum(t.km for t in self.tramos)

    @property
    def litros_total(self):
        return sum((t.litros for t in self.tramos), Decimal("0"))

    @property
    def ultimo(self):
        return self.tramos[-1] if self.tramos else None


def consumo(vehiculo):
    """Calcula el rendimiento entre tanques llenos consecutivos.

    Los litros del tramo son todas las cargas posteriores al llenado anterior, hasta el llenado que lo cierra
    (incluido). Las recargas parciales antes del primer llenado no cuentan.
    """
    tramos = []
    lleno_anterior = None
    acumulado = Decimal("0")
    for recarga in Recarga.objects.filter(vehiculo=vehiculo).order_by("kilometraje", "fecha", "id"):
        if lleno_anterior is not None:
            acumulado += recarga.litros
        if recarga.tanque_lleno:
            if lleno_anterior is not None and recarga.kilometraje > lleno_anterior and acumulado > 0:
                tramos.append(Tramo(recarga, recarga.kilometraje - lleno_anterior, acumulado))
            lleno_anterior = recarga.kilometraje
            acumulado = Decimal("0")
    return ResumenConsumo(tramos)


# ---------- Gastos ----------

def gastos(vehiculo, dias=365, hoy=None):
    desde = (hoy or timezone.localdate()) - timedelta(days=dias)
    zero = Decimal("0")
    en_servicios = Mantenimiento.objects.filter(vehiculo=vehiculo, fecha__gte=desde).aggregate(total=Sum("costo"))
    en_recargas = Recarga.objects.filter(vehiculo=vehiculo, fecha__gte=desde).aggregate(
        total=Sum("costo"), litros=Sum("litros")
    )
    mantenimiento = en_servicios["total"] or zero
    combustible = en_recargas["total"] or zero
    return {
        "mantenimiento": mantenimiento,
        "combustible": combustible,
        "total": mantenimiento + combustible,
        "litros": en_recargas["litros"] or zero,
    }
