"""Base de todas las vistas de la API móvil: sesión por token, errores en JSON y transacciones.

- Solo entran Clientes: cualquier cuenta del equipo (operador, administrador, staff) se rechaza.
- Las respuestas de error siempre tienen la misma forma (ver errores.py), incluso un fallo inesperado.
- Las vistas no abren transacción por petición (los GET no la necesitan): las que escriben (POST, PUT, PATCH,
  DELETE) corren dentro de una sola transacción y, si algo falla, no queda nada a medias.
"""
import json
import logging

from django.core.exceptions import RequestDataTooBig
from django.db import transaction
from django.http import Http404
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from apps.clientes.models import Cliente
from apps.clientes.services.clientes import asegurar_cliente
from apps.movil import errores
from apps.movil.errores import ErrorApi
from apps.movil.limites import ip_de
from apps.movil.servicios import sesion, tokens

registro = logging.getLogger("carpulse.movil")

METODOS_QUE_ESCRIBEN = ("POST", "PUT", "PATCH", "DELETE")
CUERPO_MAXIMO = 65536


def token_de(request):
    """El token del encabezado 'Authorization: Bearer ...' (o None)."""
    encabezado = request.META.get("HTTP_AUTHORIZATION", "")
    partes = encabezado.split(None, 1)
    if len(partes) == 2 and partes[0].lower() == "bearer":
        return partes[1].strip()
    return None


def autenticar(request):
    """Deja en la petición: token (registro), usuario y cliente. Lanza ErrorApi si no corresponde."""
    registro_token = tokens.buscar(token_de(request))
    if registro_token is None:
        raise errores.no_autenticado()
    usuario = registro_token.usuario
    sesion.validar_cuenta_de_cliente(usuario)
    cliente = Cliente.objects.filter(usuario=usuario).first() or asegurar_cliente(usuario)
    tokens.registrar_uso(registro_token, ip_de(request))
    request.token = registro_token
    request.usuario = usuario
    request.cliente = cliente


@method_decorator(csrf_exempt, name="dispatch")
@method_decorator(transaction.non_atomic_requests, name="dispatch")
class VistaApi(View):
    exige_sesion = True

    def dispatch(self, request, *args, **kwargs):
        try:
            if self.exige_sesion:
                autenticar(request)
            nombre = request.method.lower()
            manejador = getattr(self, nombre, None) if nombre in self.http_method_names else None
            if manejador is None:
                raise ErrorApi(
                    405, "metodo_no_permitido", "Esa operación no está disponible aquí.",
                    cabeceras={"Allow": ", ".join(self._allowed_methods())},
                )
            if request.method in METODOS_QUE_ESCRIBEN:
                with transaction.atomic():
                    return manejador(request, *args, **kwargs)
            return manejador(request, *args, **kwargs)
        except ErrorApi as error:
            return error.respuesta()
        except Http404 as error:
            return errores.no_encontrado(str(error) or "No encontramos lo que buscas.").respuesta()
        except Exception:
            registro.exception("Error inesperado en la API móvil (%s %s)", request.method, request.path)
            return ErrorApi(500, "error_interno", "Algo salió mal de nuestro lado. Inténtalo de nuevo.").respuesta()

    # ---------- Lo que leen las vistas ----------

    def cuerpo(self, request):
        """El cuerpo JSON como diccionario ({} si viene vacío)."""
        try:
            largo = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            largo = 0
        if largo > CUERPO_MAXIMO:
            raise ErrorApi(413, "cuerpo_muy_grande", "La petición es demasiado grande.")
        try:
            crudo = request.body
        except RequestDataTooBig:
            raise ErrorApi(413, "cuerpo_muy_grande", "La petición es demasiado grande.")
        if len(crudo) > CUERPO_MAXIMO:
            raise ErrorApi(413, "cuerpo_muy_grande", "La petición es demasiado grande.")
        if not crudo.strip():
            return {}
        try:
            datos = json.loads(crudo)
        except (ValueError, UnicodeDecodeError):
            raise ErrorApi(400, "json_invalido", "No pudimos leer los datos enviados.")
        if not isinstance(datos, dict):
            raise ErrorApi(400, "json_invalido", "Los datos deben enviarse como un objeto JSON.")
        return datos


class VistaPublica(VistaApi):
    exige_sesion = False


class RutaDesconocida(VistaPublica):
    """Cualquier ruta que no existe bajo /api/movil/ responde en JSON (no con una página HTML)."""

    def dispatch(self, request, *args, **kwargs):
        return errores.no_encontrado("Esa dirección no existe.").respuesta()
