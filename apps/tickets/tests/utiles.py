from django.test import Client

from apps.tickets.services import tickets as servicio
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador


def entrar(usuario):
    c = Client()
    c.force_login(usuario, backend=BACKEND)
    return c


def equipo():
    """(operador, administrador)."""
    return crear_operador("operador@example.com", "EMP-001"), crear_administrador("admin@example.com", "EMP-900")


def abrir(cliente_usuario=None, asunto="No enciende la luz MIL", mensaje="Se prende la luz del motor y no sé por qué.", **extra):
    cliente_usuario = cliente_usuario or crear_cliente("carla@example.com")
    ticket = servicio.crear(
        cliente_usuario.cliente, categoria=extra.pop("categoria", "tecnico"), asunto=asunto, mensaje=mensaje, **extra
    )
    return cliente_usuario, ticket
