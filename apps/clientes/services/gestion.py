"""Suspender y reactivar cuentas de clientes (Operator y Administrator)."""
from django.db import transaction

from apps.auditoria import acciones
from apps.auditoria.services.registro import registrar
from apps.clientes.models import Cliente
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_SUSPENDIDO, ROLES_PERSONAL
from apps.usuarios.models import Usuario
from apps.usuarios.sesiones import cerrar_otras_sesiones


class ErrorClientes(Exception):
    pass


def _exigir_personal(actor):
    if actor is None or not actor.tiene_algun_rol(ROLES_PERSONAL):
        raise ErrorClientes("Solo el personal puede gestionar cuentas de clientes.")


def _cargar(cliente_id):
    cliente = Cliente.objects.get(pk=cliente_id)
    usuario = Usuario.objects.select_for_update().get(pk=cliente.usuario_id)
    if usuario.es_personal:
        raise ErrorClientes("Las cuentas del equipo no se gestionan desde aquí.")
    return cliente, usuario


@transaction.atomic
def suspender(cliente_id, actor, motivo):
    _exigir_personal(actor)
    motivo = (motivo or "").strip()
    if not motivo:
        raise ErrorClientes("Indique el motivo de la suspensión.")
    if len(motivo) > 200:
        raise ErrorClientes("El motivo no puede superar 200 caracteres.")
    cliente, usuario = _cargar(cliente_id)
    if usuario.estado_id != ESTADO_ACTIVO:
        raise ErrorClientes("Solo se puede suspender una cuenta activa.")
    usuario.estado_id = ESTADO_SUSPENDIDO
    usuario.save()
    cerrar_otras_sesiones(usuario)
    cerrar_otras_sesiones(usuario, canal="api")
    registrar(actor, acciones.CLIENTE_SUSPENDIDO, "cliente", cliente.pk, usuario.correo, motivo)
    return usuario


@transaction.atomic
def reactivar(cliente_id, actor):
    _exigir_personal(actor)
    cliente, usuario = _cargar(cliente_id)
    if usuario.estado_id != ESTADO_SUSPENDIDO:
        raise ErrorClientes("La cuenta no está suspendida.")
    usuario.estado_id = ESTADO_ACTIVO
    usuario.save()
    registrar(actor, acciones.CLIENTE_REACTIVADO, "cliente", cliente.pk, usuario.correo)
    return usuario
