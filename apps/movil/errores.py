"""Errores de la API móvil: llevan el estado HTTP, un código estable (para la app) y un mensaje en español.

Todas las respuestas de error tienen la misma forma:
    {"error": {"codigo": "...", "mensaje": "...", "campos": {"campo": ["problema", ...]}}}
"""
from django.http import JsonResponse

MENSAJE_GENERAL = "Revisa los datos indicados."


class ErrorApi(Exception):
    def __init__(self, estado, codigo, mensaje, *, campos=None, datos=None, cabeceras=None):
        super().__init__(mensaje)
        self.estado = estado
        self.codigo = codigo
        self.mensaje = mensaje
        self.campos = campos or {}
        self.datos = datos
        self.cabeceras = cabeceras or {}

    def respuesta(self):
        cuerpo = {"codigo": self.codigo, "mensaje": self.mensaje, "campos": self.campos}
        if self.datos:
            cuerpo["datos"] = self.datos
        respuesta = JsonResponse({"error": cuerpo}, status=self.estado, json_dumps_params={"ensure_ascii": False})
        for nombre, valor in self.cabeceras.items():
            respuesta[nombre] = valor
        return respuesta


def no_autenticado(mensaje="Tu sesión venció. Inicia sesión de nuevo."):
    return ErrorApi(401, "no_autenticado", mensaje)


def no_encontrado(mensaje="No encontramos lo que buscas."):
    return ErrorApi(404, "no_encontrado", mensaje)


def regla(mensaje):
    """Una regla del negocio impide lo pedido (ticket cerrado, límite alcanzado, tarjeta ya usada...)."""
    return ErrorApi(400, "regla_negocio", mensaje)


def datos_invalidos(campos, mensaje=MENSAJE_GENERAL):
    return ErrorApi(400, "datos_invalidos", mensaje, campos=campos)


def de_formulario(formulario):
    """Convierte los errores de un formulario de Django en un ErrorApi 400 con el detalle por campo."""
    campos = {
        campo: [item["message"] for item in lista]
        for campo, lista in formulario.errors.get_json_data().items()
    }
    generales = campos.get("__all__") or []
    primero = generales[0] if generales else next((lista[0] for lista in campos.values() if lista), MENSAJE_GENERAL)
    return datos_invalidos(campos, primero)


def de_validacion(error):
    """Convierte un ValidationError de Django (por ejemplo, el de un modelo al guardar) en un ErrorApi 400."""
    if hasattr(error, "error_dict"):
        campos = {campo: list(mensajes) for campo, mensajes in error.message_dict.items()}
    else:
        campos = {"__all__": list(error.messages)}
    generales = campos.get("__all__") or []
    primero = generales[0] if generales else next((lista[0] for lista in campos.values() if lista), MENSAJE_GENERAL)
    return datos_invalidos(campos, primero)


def validar(formulario):
    """Valida un formulario o lanza el ErrorApi 400. Devuelve los datos limpios."""
    if not formulario.is_valid():
        raise de_formulario(formulario)
    return formulario.cleaned_data
