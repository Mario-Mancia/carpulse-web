"""Crear, leer y limpiar notificaciones."""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.notificaciones.models import Notificacion

RETENCION_LEIDAS_DIAS = 90
RETENCION_MAXIMA_DIAS = 365


def crear(usuario, *, clave, tipo, nivel, titulo, mensaje="", enlace="", vehiculo=None, correo=False):
    """Crea el aviso. Devuelve la notificación nueva, o None si ya existía una con esa clave para la persona."""
    notificacion = Notificacion(
        usuario=usuario,
        vehiculo=vehiculo,
        tipo=tipo,
        nivel=nivel,
        titulo=titulo[:120],
        mensaje=(mensaje or "")[:300],
        enlace=enlace or "",
        clave=clave[:80],
        correo_pendiente=bool(correo),
    )
    try:
        with transaction.atomic():
            notificacion.save()
    except IntegrityError:
        return None
    except ValidationError:
        # save() valida la unicidad antes de insertar: si el motivo es "ya existía", no es un error.
        if Notificacion.objects.filter(usuario=usuario, clave=notificacion.clave).exists():
            return None
        raise
    return notificacion


def obtener(usuario, pk):
    """La notificación `pk` de esa persona, o None (nunca la de otra)."""
    return Notificacion.objects.filter(usuario=usuario, pk=pk).first()


def marcar_leida(usuario, pk):
    """True si existe (aunque ya estuviera leída); False si no es de la persona o no existe."""
    notificacion = obtener(usuario, pk)
    if notificacion is None:
        return False
    if notificacion.leida_en is None:
        Notificacion.objects.filter(pk=pk, leida_en__isnull=True).update(leida_en=timezone.now())
    return True


def marcar_todas(usuario):
    """Marca como leídas todas las pendientes de la persona. Devuelve cuántas eran."""
    return Notificacion.objects.filter(usuario=usuario, leida_en__isnull=True).update(leida_en=timezone.now())


def eliminar(usuario, pk):
    borradas, _ = Notificacion.objects.filter(usuario=usuario, pk=pk).delete()
    return borradas > 0


def purgar(ahora=None):
    """Borra las leídas con más de 90 días y cualquiera con más de un año. Devuelve cuántas."""
    ahora = ahora or timezone.now()
    leidas = getattr(settings, "NOTIFICACIONES_RETENCION_DIAS", RETENCION_LEIDAS_DIAS)
    maximo = getattr(settings, "NOTIFICACIONES_RETENCION_MAXIMA_DIAS", RETENCION_MAXIMA_DIAS)
    total = 0
    for filtro in (
        {"leida_en__isnull": False, "creada_en__lt": ahora - timedelta(days=leidas)},
        {"creada_en__lt": ahora - timedelta(days=maximo)},
    ):
        borradas, _ = Notificacion.objects.filter(**filtro).delete()
        total += borradas
    return total
