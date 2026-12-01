from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string
from django.utils import timezone

from apps.notificaciones.models import Nivel, Notificacion, TipoNotificacion

BASE_PRUEBA = "http://localhost:8000"


def _aviso(tipo, nivel, titulo, mensaje, enlace=""):
    return Notificacion(tipo=tipo, nivel=nivel, titulo=titulo, mensaje=mensaje, enlace=enlace, creada_en=timezone.now())


def _muestras(direccion):
    """(clave, asunto, plantilla sin extensión, contexto) de cada correo que envía la plataforma."""
    usuario = SimpleNamespace(nombres="Carla", apellidos="Mendoza")
    sitio = SimpleNamespace(name="CarPulse", domain=direccion.split("//", 1)[-1])
    cuenta = {
        "user": usuario,
        "current_site": sitio,
        "activate_url": f"{direccion}/accounts/confirm-email/MQ:1vQxyz:Fq8wG0aZkLkYV2mHhU4sT6dPqRw/",
        "key": "MQ:1vQxyz:Fq8wG0aZkLkYV2mHhU4sT6dPqRw",
        "password_reset_url": f"{direccion}/accounts/password/reset/key/4-d1b2c3-0a9f8e7d6c5b4a3f2e1d/",
        "signup_url": f"{direccion}/accounts/signup/",
        "timestamp": timezone.now(),
        "ip": "190.86.12.40",
    }
    aviso_critico = _aviso(
        TipoNotificacion.ALERTA, Nivel.CRITICO, "Alerta crítica en Mi auto",
        "La temperatura del motor llegó a 112 °C. Detén el vehículo en un lugar seguro y apaga el motor.",
        "/cliente/vehiculos/1/",
    )
    aviso_aviso = _aviso(
        TipoNotificacion.RECORDATORIO, Nivel.AVISO, "Cambio de aceite vencido",
        "Tu Mi auto pasó los 5000 km desde el último cambio de aceite.",
    )
    aviso_info = _aviso(
        TipoNotificacion.TICKET, Nivel.INFO, "Respondieron tu ticket",
        "El equipo de soporte respondió a tu consulta sobre el dispositivo.", "/cliente/soporte/",
    )

    def aviso(n):
        return {
            "usuario": usuario,
            "notificacion": n,
            "nombre_plataforma": "CarPulse",
            "direccion": f"{direccion}{n.enlace}" if n.enlace else "",
        }

    return [
        ("aviso-critico", n_asunto(aviso_critico), "notificaciones/correo", aviso(aviso_critico)),
        ("aviso-aviso", n_asunto(aviso_aviso), "notificaciones/correo", aviso(aviso_aviso)),
        ("aviso-info", n_asunto(aviso_info), "notificaciones/correo", aviso(aviso_info)),
        ("confirmar-registro", "Confirma tu correo", "account/email/email_confirmation_signup_message", cuenta),
        ("restablecer", "Restablece tu contraseña", "account/email/password_reset_key_message", cuenta),
        ("desconocida", "No encontramos una cuenta", "account/email/unknown_account_message", cuenta),
        ("ya-existe", "Ya tienes una cuenta", "account/email/account_already_exists_message", cuenta),
        ("clave-cambiada", "Tu contraseña fue cambiada", "account/email/password_changed_message", cuenta),
    ]


def n_asunto(n):
    return f"[CarPulse] {n.titulo}"


class Command(BaseCommand):
    help = (
        "Envía correos de muestra con el diseño actual (avisos y correos de cuenta) para ver cómo llegan, "
        "o los guarda como archivos .html con --guardar. Usa datos inventados: no toca la base de datos."
    )

    def add_arguments(self, parser):
        parser.add_argument("destino", nargs="?", help="Correo al que se envían las muestras.")
        parser.add_argument("--guardar", metavar="CARPETA", help="Guarda las muestras como .html en esa carpeta (no envía).")
        parser.add_argument("--solo", metavar="CLAVE", help="Una sola muestra. Si no existe, se muestran las claves.")
        parser.add_argument("--direccion", default=None, help=f"Dirección base de los enlaces (por defecto {BASE_PRUEBA}).")

    def handle(self, *args, **opciones):
        destino = opciones["destino"]
        carpeta = opciones["guardar"]
        if not destino and not carpeta:
            raise CommandError("Indica un correo de destino o usa --guardar CARPETA.")
        direccion = (opciones["direccion"] or getattr(settings, "SITIO_URL", BASE_PRUEBA)).rstrip("/")
        muestras = _muestras(direccion)
        if opciones["solo"]:
            elegidas = [m for m in muestras if m[0] == opciones["solo"]]
            if not elegidas:
                raise CommandError("Claves disponibles: " + ", ".join(m[0] for m in muestras))
            muestras = elegidas
        if carpeta:
            Path(carpeta).mkdir(parents=True, exist_ok=True)
        prefijo = getattr(settings, "ACCOUNT_EMAIL_SUBJECT_PREFIX", "")
        enviados = guardados = 0
        for clave, asunto, plantilla, contexto in muestras:
            try:
                html = render_to_string(f"{plantilla}.html", contexto)
            except Exception as error:
                self.stderr.write(f"  ! {clave}: no se pudo generar el HTML ({error})")
                continue
            if carpeta:
                (Path(carpeta) / f"{clave}.html").write_text(html, encoding="utf-8")
                guardados += 1
                continue
            try:
                texto = render_to_string(f"{plantilla}.txt", contexto)
            except Exception:  # la parte de texto es solo un respaldo: nunca debe impedir la prueba
                texto = "Este correo se ve mejor en un cliente con formato HTML."
            asunto_final = asunto if asunto.startswith("[") else f"{prefijo}{asunto}"
            mensaje = EmailMultiAlternatives(subject=f"[Muestra] {asunto_final}", body=texto, to=[destino])
            mensaje.attach_alternative(html, "text/html")
            try:
                mensaje.send()
            except Exception as error:
                raise CommandError(f"No se pudo enviar ({clave}): {error}")
            enviados += 1
            self.stdout.write(f"  Enviado: {clave}")
        if carpeta:
            self.stdout.write(self.style.SUCCESS(f"{guardados} muestras guardadas en {carpeta}"))
        else:
            self.stdout.write(self.style.SUCCESS(f"{enviados} correos de muestra enviados a {destino}"))
