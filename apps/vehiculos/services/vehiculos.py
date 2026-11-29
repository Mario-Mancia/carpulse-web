import re

from django.core.exceptions import ValidationError
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.dispositivos.models import Dispositivo
from apps.vehiculos.models import Vehiculo
from apps.vehiculos.models.vehiculo import ANIO_MAXIMO, ANIO_MINIMO, ODOMETRO_MAXIMO

VIN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
MONITORES = re.compile(r"^[oin]{6}$")
PROTOCOLO = re.compile(r"[^A-Za-z0-9 _.\-/]")
REFRESCO_ODOMETRO = timedelta(hours=1)  # mismo km: se renueva la fecha como máximo cada hora


class ErrorVehiculos(Exception):
    pass


def crear_para_dispositivo(dispositivo):
    """Devuelve el vehículo activo del dispositivo; si no existe lo crea (alias 'Vehículo N')."""
    if not dispositivo.cliente_id:
        raise ErrorVehiculos("El dispositivo no está vinculado a ningún cliente.")
    existente = Vehiculo.objects.filter(dispositivo=dispositivo, activo=True).first()
    if existente:
        return existente
    numero = Vehiculo.objects.filter(cliente_id=dispositivo.cliente_id, activo=True).count() + 1
    try:
        with transaction.atomic():
            return Vehiculo.objects.create(
                cliente_id=dispositivo.cliente_id, dispositivo=dispositivo, alias=f"Vehículo {numero}"
            )
    except (IntegrityError, ValidationError):
        # Otra solicitud lo creó al mismo tiempo.
        return Vehiculo.objects.get(dispositivo=dispositivo, activo=True)


def asegurar_vehiculos(cliente):
    """Crea el vehículo de cada dispositivo vinculado que aún no lo tenga (cuentas anteriores a esta fase)."""
    for dispositivo in Dispositivo.objects.filter(cliente=cliente, vehiculo__isnull=True).order_by("vinculado_en", "id"):
        crear_para_dispositivo(dispositivo)


def archivar_de_dispositivo(dispositivo):
    """Archiva el vehículo del dispositivo (se usa al desvincularlo). Devuelve cuántos archivó."""
    return Vehiculo.objects.filter(dispositivo=dispositivo).update(
        activo=False, dispositivo=None, actualizado_en=timezone.now()
    )


def aplicar_reporte(vehiculo, *, vin=None, anio=None, protocolo=None, monitores=None, odometro=None, ahora=None):
    """Guarda lo que reportó el dispositivo. Ignora lo que no tenga formato válido.

    - El VIN y el protocolo del vehículo siempre se actualizan (la fuente es la computadora del auto).
    - El año solo se rellena si el cliente aún no lo escribió.
    - El kilometraje ("odometro") solo llega si el vehículo lo expone; se guarda con la hora en que llegó.
    """
    cambios = []

    if isinstance(vin, str):
        vin = vin.strip().upper()
        if VIN.match(vin) and vin != vehiculo.vin:
            vehiculo.vin = vin
            cambios.append("vin")

    if isinstance(anio, int) and not isinstance(anio, bool):
        if vehiculo.anio is None and ANIO_MINIMO <= anio <= ANIO_MAXIMO:
            vehiculo.anio = anio
            cambios.append("anio")

    if isinstance(protocolo, str):
        protocolo = PROTOCOLO.sub("", protocolo).strip()[:14]
        if protocolo and protocolo != vehiculo.protocolo_obd:
            vehiculo.protocolo_obd = protocolo
            cambios.append("protocolo_obd")

    if isinstance(monitores, str) and MONITORES.match(monitores) and monitores != vehiculo.monitores:
        vehiculo.monitores = monitores
        vehiculo.monitores_en = timezone.now()
        cambios += ["monitores", "monitores_en"]

    if isinstance(odometro, int) and not isinstance(odometro, bool) and 0 <= odometro <= ODOMETRO_MAXIMO:
        ahora = ahora or timezone.now()
        if (
            odometro != vehiculo.odometro_km
            or vehiculo.odometro_en is None
            or ahora - vehiculo.odometro_en >= REFRESCO_ODOMETRO
        ):
            vehiculo.odometro_km = odometro
            vehiculo.odometro_en = ahora
            cambios += ["odometro_km", "odometro_en"]

    if cambios:
        vehiculo.save(update_fields=cambios + ["actualizado_en"])
    return bool(cambios)
