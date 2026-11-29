from apps.auditoria.models import Registro


def registrar(actor, accion, objeto_tipo, objeto_id="", objeto_texto="", detalle=None):
    """Anota una acción. Dentro de la misma transacción que el cambio: si el cambio falla, no queda anotada."""
    autenticado = actor is not None and getattr(actor, "pk", None) is not None
    return Registro.objects.create(
        actor=actor if autenticado else None,
        actor_correo=actor.correo if autenticado else "sistema",
        accion=accion,
        objeto_tipo=objeto_tipo,
        objeto_id=str(objeto_id or ""),
        objeto_texto=(objeto_texto or "")[:200],
        detalle=(detalle or "")[:300] or None,
    )
