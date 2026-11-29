import json
import logging
import time

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from apps.api import limites
from apps.dispositivos.services.dispositivos import verificar_credencial
from apps.dispositivos.services.tarjetas import normalizar_serial
from apps.telemetria.services.ingesta import ErrorIngesta, procesar_sincronizacion

registro = logging.getLogger("carpulse.api")


def _respuesta(datos, estado=200, **cabeceras):
    respuesta = JsonResponse(datos, status=estado)
    for nombre, valor in cabeceras.items():
        respuesta[nombre.replace("_", "-")] = valor
    return respuesta


def _error(codigo, estado, **cabeceras):
    return _respuesta({"error": codigo}, estado, **cabeceras)


@method_decorator(csrf_exempt, name="dispatch")
class SincronizarView(View):
    """POST /api/v1/device/sync/ — lo llama el ESP32 con X-Device-Serial y X-Device-Code."""

    http_method_names = ["post"]

    def post(self, request):
        ip = request.META.get("REMOTE_ADDR")
        if limites.excedido(ip):
            return _error("demasiados_intentos", 429, Retry_After=limites.espera_segundos())

        maximo = getattr(settings, "API_SYNC_MAX_BYTES", 65536)
        try:
            if int(request.META.get("CONTENT_LENGTH") or 0) > maximo:
                return _error("cuerpo_demasiado_grande", 413)
            cuerpo = request.body
        except (ValueError, RequestDataTooBig):
            return _error("cuerpo_demasiado_grande", 413)
        if len(cuerpo) > maximo:
            return _error("cuerpo_demasiado_grande", 413)

        serial = request.headers.get("X-Device-Serial", "")
        codigo = request.headers.get("X-Device-Code", "")
        if not serial or not codigo or len(serial) > 40 or len(codigo) > 32:
            limites.registrar_fallo(ip)
            return _error("credenciales_invalidas", 401)
        dispositivo = verificar_credencial(serial, codigo)
        if dispositivo is None:
            limites.registrar_fallo(ip)
            registro.warning("Credenciales de dispositivo inválidas desde %s", ip)
            return _error("credenciales_invalidas", 401)

        if dispositivo.bloqueado:
            return _error("dispositivo_bloqueado", 403)
        if not dispositivo.cliente_id:
            return _error("dispositivo_sin_vincular", 403)

        try:
            carga = json.loads(cuerpo.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return _error("json_invalido", 400)
        if isinstance(carga, dict) and isinstance(carga.get("serial"), str):
            if normalizar_serial(carga["serial"]) != dispositivo.serial:
                return _error("serial_distinto", 400)

        try:
            resultado = procesar_sincronizacion(dispositivo, carga, ip=ip)
        except ErrorIngesta as error:
            return _error(error.codigo, error.estado)

        return _respuesta({"accepted": resultado["accepted"], "server_time": int(time.time())})
