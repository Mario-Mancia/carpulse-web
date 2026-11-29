from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.core.admin_utils import registrar

registrar(Mantenimiento, search_fields=["vehiculo__alias", "vehiculo__cliente__correo", "taller"])
registrar(Recarga, search_fields=["vehiculo__alias", "vehiculo__cliente__correo"])
registrar(Recordatorio, search_fields=["vehiculo__alias", "vehiculo__cliente__correo"])
