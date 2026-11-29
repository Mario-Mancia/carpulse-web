from apps.vehiculos.models import Vehiculo


def vehiculos_de(cliente):
    """Vehículos activos del cliente, del más antiguo al más nuevo."""
    return Vehiculo.objects.filter(cliente=cliente, activo=True).select_related("dispositivo")


def vehiculo_de(cliente, pk):
    """Un vehículo activo del cliente, o None (nunca devuelve el de otro cliente)."""
    return vehiculos_de(cliente).filter(pk=pk).first()
