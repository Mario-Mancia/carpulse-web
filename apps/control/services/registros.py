"""Alta, edición y baja de servicios, recargas y recordatorios de un vehículo."""
from django.db import IntegrityError, transaction

from apps.control.models import Mantenimiento, Recarga, Recordatorio, TipoMantenimiento

MAX_REGISTROS = 2000

CAMPOS_MANTENIMIENTO = ("tipo", "fecha", "kilometraje", "costo", "taller", "notas")
CAMPOS_RECARGA = ("fecha", "kilometraje", "litros", "costo", "tanque_lleno")
CAMPOS_RECORDATORIO = ("tipo", "cada_km", "cada_dias", "activo")

# Intervalos orientativos (km, días). Cada vehículo y cada manual pueden pedir otros.
PLAN_SUGERIDO = (
    (TipoMantenimiento.ACEITE, 5000, 180),
    (TipoMantenimiento.FILTRO_AIRE, 15000, 365),
    (TipoMantenimiento.LLANTAS, 10000, 365),
    (TipoMantenimiento.FRENOS, 20000, 365),
    (TipoMantenimiento.REFRIGERANTE, 40000, 730),
    (TipoMantenimiento.BATERIA, None, 1095),
)


class ErrorControl(Exception):
    pass


def _exigir_activo(vehiculo):
    if vehiculo is None or not vehiculo.activo:
        raise ErrorControl("Este vehículo está archivado y ya no admite cambios.")


def _datos(datos, campos):
    return {campo: datos[campo] for campo in campos if campo in datos}


def _crear(modelo, vehiculo, datos, campos):
    _exigir_activo(vehiculo)
    if modelo.objects.filter(vehiculo=vehiculo).count() >= MAX_REGISTROS:
        raise ErrorControl(f"Se alcanzó el máximo de {MAX_REGISTROS} registros por vehículo.")
    objeto = modelo(vehiculo=vehiculo, **_datos(datos, campos))
    objeto.save()
    return objeto


def _actualizar(objeto, datos, campos):
    _exigir_activo(objeto.vehiculo)
    for campo, valor in _datos(datos, campos).items():
        setattr(objeto, campo, valor)
    objeto.save()
    return objeto


def _eliminar(objeto):
    _exigir_activo(objeto.vehiculo)
    objeto.delete()


# ---------- Mantenimientos ----------

@transaction.atomic
def crear_mantenimiento(vehiculo, datos):
    return _crear(Mantenimiento, vehiculo, datos, CAMPOS_MANTENIMIENTO)


@transaction.atomic
def actualizar_mantenimiento(mantenimiento, datos):
    return _actualizar(mantenimiento, datos, CAMPOS_MANTENIMIENTO)


@transaction.atomic
def eliminar_mantenimiento(mantenimiento):
    _eliminar(mantenimiento)


# ---------- Recargas ----------

@transaction.atomic
def crear_recarga(vehiculo, datos):
    return _crear(Recarga, vehiculo, datos, CAMPOS_RECARGA)


@transaction.atomic
def actualizar_recarga(recarga, datos):
    return _actualizar(recarga, datos, CAMPOS_RECARGA)


@transaction.atomic
def eliminar_recarga(recarga):
    _eliminar(recarga)


# ---------- Recordatorios ----------

def _tipo_repetido(vehiculo, tipo, excluir_pk=None):
    return Recordatorio.objects.filter(vehiculo=vehiculo, tipo=tipo).exclude(pk=excluir_pk).exists()


def _mensaje_repetido():
    return "Ya hay un recordatorio para ese servicio. Edítelo en lugar de crear otro."


def crear_recordatorio(vehiculo, datos):
    _exigir_activo(vehiculo)
    if _tipo_repetido(vehiculo, datos.get("tipo")):
        raise ErrorControl(_mensaje_repetido())
    try:
        with transaction.atomic():
            return _crear(Recordatorio, vehiculo, datos, CAMPOS_RECORDATORIO)
    except IntegrityError:
        raise ErrorControl(_mensaje_repetido())


def actualizar_recordatorio(recordatorio, datos):
    _exigir_activo(recordatorio.vehiculo)
    if "tipo" in datos and _tipo_repetido(recordatorio.vehiculo, datos["tipo"], excluir_pk=recordatorio.pk):
        raise ErrorControl(_mensaje_repetido())
    try:
        with transaction.atomic():
            return _actualizar(recordatorio, datos, CAMPOS_RECORDATORIO)
    except IntegrityError:
        raise ErrorControl(_mensaje_repetido())


@transaction.atomic
def eliminar_recordatorio(recordatorio):
    _eliminar(recordatorio)


@transaction.atomic
def cargar_plan_sugerido(vehiculo):
    """Crea los recordatorios sugeridos que falten. Devuelve cuántos creó."""
    _exigir_activo(vehiculo)
    existentes = set(Recordatorio.objects.filter(vehiculo=vehiculo).values_list("tipo", flat=True))
    creados = 0
    for tipo, cada_km, cada_dias in PLAN_SUGERIDO:
        if tipo.value in existentes:
            continue
        Recordatorio(vehiculo=vehiculo, tipo=tipo.value, cada_km=cada_km, cada_dias=cada_dias).save()
        creados += 1
    return creados
