from apps.notificaciones.models import Nivel, TipoNotificacion
from apps.notificaciones.services.notificaciones import crear


def aviso(usuario, n=1, **extra):
    datos = {
        "clave": f"prueba:{n}",
        "tipo": TipoNotificacion.SISTEMA,
        "nivel": Nivel.INFO,
        "titulo": f"Aviso {n}",
        "mensaje": "Mensaje de prueba.",
        "enlace": "/cliente/",
    }
    datos.update(extra)
    return crear(usuario, **datos)
