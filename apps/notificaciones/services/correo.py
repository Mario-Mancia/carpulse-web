"""Envío de los avisos por correo. Se hace aparte (comando procesar_notificaciones) para no frenar al dispositivo."""
import logging

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from apps.core.services import plataforma
from apps.notificaciones.models import Notificacion

registro = logging.getLogger(__name__)
INTENTOS_MAXIMOS = 5


def _direccion_base():
    try:
        dominio = Site.objects.get_current().domain
    except Exception:
        return ""
    if not dominio or dominio == "example.com":
        return ""
    return f"{'http' if settings.DEBUG else 'https'}://{dominio}"


def _nombre():
    configuracion = plataforma.configuracion()
    return configuracion.nombre_plataforma if configuracion else "CarPulse"


def enviar_pendientes(limite=100, ahora=None):
    """Envía los avisos con correo pendiente. Devuelve (enviados, fallidos).

    Un envío fallido se reintenta en la siguiente ejecución, hasta 5 veces; después se abandona.
    """
    ahora = ahora or timezone.now()
    nombre = _nombre()
    base = _direccion_base()
    enviados = fallidos = 0
    pendientes = Notificacion.objects.filter(correo_pendiente=True).select_related("usuario").order_by("creada_en")
    for notificacion in pendientes[:limite]:
        contexto = {
            "nombre_plataforma": nombre,
            "notificacion": notificacion,
            "usuario": notificacion.usuario,
            "direccion": f"{base}{notificacion.enlace}" if base and notificacion.enlace else "",
        }
        try:
            mensaje = EmailMultiAlternatives(
                subject=f"[{nombre}] {notificacion.titulo}",
                body=render_to_string("notificaciones/correo.txt", contexto),
                to=[notificacion.usuario.correo],
            )
            mensaje.attach_alternative(render_to_string("notificaciones/correo.html", contexto), "text/html")
            mensaje.send()
        except Exception:
            registro.exception("No se pudo enviar el aviso %s por correo", notificacion.pk)
            intentos = notificacion.correo_intentos + 1
            Notificacion.objects.filter(pk=notificacion.pk).update(
                correo_intentos=intentos, correo_pendiente=intentos < INTENTOS_MAXIMOS
            )
            fallidos += 1
        else:
            Notificacion.objects.filter(pk=notificacion.pk).update(correo_pendiente=False, correo_enviado_en=ahora)
            enviados += 1
    return enviados, fallidos
