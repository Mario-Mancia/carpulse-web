from apps.dispositivos.services import dispositivos as servicio
from apps.usuarios.tests.utiles import crear_administrador


def crear_tarjetas(cantidad=2, nombre="Lote de prueba", actor=None):
    """Devuelve (lote, [(serial, codigo), ...]) con dispositivos reales en la base."""
    actor = actor or crear_administrador(correo="generador@example.com", codigo="EMP-990")
    return servicio.crear_lote(nombre=nombre, cantidad=cantidad, actor=actor)
