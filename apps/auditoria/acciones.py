"""Acciones que se registran y su texto para mostrar."""

EMPLEADO_CREADO = "EMPLEADO_CREADO"
EMPLEADO_EDITADO = "EMPLEADO_EDITADO"
CLAVE_RESTABLECIDA = "CLAVE_RESTABLECIDA"
CLIENTE_SUSPENDIDO = "CLIENTE_SUSPENDIDO"
CLIENTE_REACTIVADO = "CLIENTE_REACTIVADO"

ETIQUETAS = {
    EMPLEADO_CREADO: "Empleado creado",
    EMPLEADO_EDITADO: "Empleado editado",
    CLAVE_RESTABLECIDA: "Contraseña restablecida",
    CLIENTE_SUSPENDIDO: "Cliente suspendido",
    CLIENTE_REACTIVADO: "Cliente reactivado",
}


def etiqueta(accion):
    return ETIQUETAS.get(accion, accion)
