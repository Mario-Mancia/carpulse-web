from apps.telemetria.tests.utiles import cliente_con_dispositivo


def vehiculo_de_prueba(correo="cliente@example.com"):
    """(usuario, vehiculo): un cliente con su tarjeta vinculada y el vehículo que se creó con ella."""
    usuario, dispositivo, _ = cliente_con_dispositivo(correo)
    return usuario, dispositivo.vehiculo
