"""Datos de la plataforma para las plantillas de correo (nombre y correo de contacto)."""
from django import template

from apps.core.services import plataforma

register = template.Library()

NOMBRE_POR_DEFECTO = "CarPulse"


def _configuracion():
    try:
        return plataforma.configuracion()
    except Exception:  # un correo nunca debe fallar por no poder leer la configuración
        return None


@register.simple_tag
def marca():
    """Nombre de la plataforma, como está en la configuración (por defecto, CarPulse)."""
    configuracion = _configuracion()
    return (configuracion.nombre_plataforma if configuracion else "") or NOMBRE_POR_DEFECTO


@register.simple_tag
def contacto():
    """Correo de contacto de la plataforma, o vacío si no se configuró."""
    configuracion = _configuracion()
    return (configuracion.correo_contacto if configuracion else "") or ""
