from apps.core.admin_utils import registrar
from apps.notificaciones.models import Notificacion

registrar(Notificacion, search_fields=["usuario__correo", "titulo", "clave"])
