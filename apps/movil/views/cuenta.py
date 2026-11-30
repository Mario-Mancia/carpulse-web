"""Perfil y ajustes del cliente (lo mismo que la pantalla de Ajustes de la web)."""
from allauth.socialaccount.models import SocialAccount

from apps.clientes.services.clientes import guardar_perfil
from apps.movil.base import VistaApi
from apps.movil.errores import validar
from apps.movil.respuestas import responder
from apps.movil.serializadores import cliente_de, usuario_de
from apps.movil.utiles import con_valores_actuales
from apps.portal.customer.forms import AjustesForm


def _cuenta(request):
    cliente = request.cliente
    return {
        "usuario": usuario_de(request.usuario),
        "cliente": cliente_de(cliente),
        "tiene_password": request.usuario.has_usable_password(),
        "google_vinculado": SocialAccount.objects.filter(user=request.usuario, provider="google").exists(),
    }


class CuentaView(VistaApi):
    def get(self, request):
        return responder(_cuenta(request))

    def put(self, request):
        cliente = request.cliente
        datos = con_valores_actuales(AjustesForm, cliente, self.cuerpo(request))
        formulario = AjustesForm(datos, instance=cliente)
        validar(formulario)
        guardar_perfil(formulario)
        request.usuario.refresh_from_db(fields=["nombres", "apellidos", "telefono"])
        return responder(_cuenta(request))

    patch = put
