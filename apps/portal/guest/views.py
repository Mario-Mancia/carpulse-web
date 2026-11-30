import logging

from django.contrib import messages
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import TemplateView

from apps.core.services import plataforma as servicio_plataforma
from apps.portal.guest.forms import ContactoForm

registro = logging.getLogger(__name__)

CONTACTO_MAX_ENVIOS = 5      # mensajes por dirección IP...
CONTACTO_VENTANA = 3600      # ...dentro de esta ventana (segundos)
MENSAJE_ENVIADO = "Recibimos tu mensaje. Te responderemos al correo que indicaste."


class InicioView(TemplateView):
    template_name = "guest/inicio.html"


class ManualView(TemplateView):
    template_name = "guest/manual.html"


class TerminosView(TemplateView):
    template_name = "guest/terminos.html"


def _limite_superado(request):
    clave = f"contacto:{request.META.get('REMOTE_ADDR', '')}"
    if cache.add(clave, 1, CONTACTO_VENTANA):
        return False
    try:
        return cache.incr(clave) > CONTACTO_MAX_ENVIOS
    except ValueError:  # la clave venció entre add e incr
        cache.set(clave, 1, CONTACTO_VENTANA)
        return False


class ContactoView(View):
    """Contacto y nosotros. El formulario envía un correo al contacto de la plataforma."""

    template_name = "guest/contacto.html"

    @staticmethod
    def _destino():
        configuracion = servicio_plataforma.configuracion()
        return (configuracion.correo_contacto or None) if configuracion else None

    def _mostrar(self, request, form, destino, estado=200):
        return render(request, self.template_name, {"form": form, "puede_escribir": bool(destino)}, status=estado)

    def get(self, request):
        destino = self._destino()
        return self._mostrar(request, ContactoForm(), destino)

    def post(self, request):
        destino = self._destino()
        if not destino:
            messages.error(request, "El formulario de contacto no está disponible por ahora.")
            return redirect("guest:contacto")
        form = ContactoForm(request.POST)
        if not form.is_valid():
            return self._mostrar(request, form, destino, 400)
        datos = form.cleaned_data
        if datos["otro_contacto"]:
            messages.success(request, MENSAJE_ENVIADO)  # un robot cree que funcionó; no se envía nada
            return redirect("guest:contacto")
        if _limite_superado(request):
            messages.warning(request, "Enviaste varios mensajes seguidos. Inténtalo de nuevo más tarde.")
            return redirect("guest:contacto")
        nombre_plataforma = servicio_plataforma.configuracion().nombre_plataforma
        cuerpo = (
            f"Mensaje enviado desde el formulario de contacto de {nombre_plataforma}.\n\n"
            f"Nombre: {datos['nombre']}\n"
            f"Correo: {datos['correo']}\n"
            f"Asunto: {form.etiqueta_asunto}\n\n"
            f"{datos['mensaje']}\n"
        )
        mensaje = EmailMessage(
            subject=f"[Contacto] {form.etiqueta_asunto}",
            body=cuerpo,
            to=[destino],
            reply_to=[datos["correo"]],
        )
        try:
            mensaje.send()
        except Exception:  # el servidor de correo puede fallar de muchas formas; la persona no debe ver un error 500
            registro.exception("No se pudo enviar el mensaje del formulario de contacto")
            form.add_error(None, "No pudimos enviar tu mensaje. Inténtalo de nuevo en unos minutos.")
            return self._mostrar(request, form, destino, 503)
        messages.success(request, MENSAJE_ENVIADO)
        return redirect("guest:contacto")
