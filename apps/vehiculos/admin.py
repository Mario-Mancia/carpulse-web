from apps.core.admin_utils import registrar
from apps.vehiculos.models import Vehiculo

registrar(Vehiculo, search_fields=["alias", "vin", "placa", "cliente__correo"])
