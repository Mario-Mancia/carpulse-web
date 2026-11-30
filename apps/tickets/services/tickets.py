"""Reglas de los tickets: abrir, responder, cambiar de estado, asignar, cerrar y calificar."""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.notificaciones.services.avisos import intentar
from apps.tickets.models import (
    ESTADOS_ACTIVOS,
    Categoria,
    EstadoTicket,
    MensajeTicket,
    Prioridad,
    Ticket,
    TipoMensaje,
)
from apps.tickets.services import avisos
from apps.usuarios.constants import GRUPO_ADMINISTRADOR, ROLES_PERSONAL

TICKETS_ACTIVOS_MAXIMO = 5
MENSAJES_POR_HORA = 20
DIAS_AUTOCIERRE = 7


class ErrorTickets(Exception):
    pass


def _es_personal(usuario):
    return usuario is not None and getattr(usuario, "pk", None) is not None and usuario.tiene_algun_rol(ROLES_PERSONAL)


def _es_administrador(usuario):
    return usuario.tiene_algun_rol((GRUPO_ADMINISTRADOR,))


def _exigir_personal(usuario):
    if not _es_personal(usuario):
        raise ErrorTickets("Solo el equipo puede hacer esto.")


def _exigir_dueno(ticket, usuario):
    if usuario is None or ticket.cliente.usuario_id != usuario.pk:
        raise ErrorTickets("No tienes acceso a este ticket.")


def _bloquear(ticket_id):
    try:
        return (
            Ticket.objects.select_for_update(of=("self",))
            .select_related("cliente__usuario", "asignado_a")
            .get(pk=ticket_id)
        )
    except Ticket.DoesNotExist:
        raise ErrorTickets("El ticket no existe.")


def _limite_mensajes(usuario):
    desde = timezone.now() - timedelta(hours=1)
    cantidad = MensajeTicket.objects.filter(autor=usuario, tipo=TipoMensaje.CLIENTE, creado_en__gte=desde).count()
    if cantidad >= MENSAJES_POR_HORA:
        raise ErrorTickets("Enviaste muchos mensajes seguidos. Inténtalo de nuevo en un rato.")


def _evento(ticket, actor, texto, interno=False):
    return MensajeTicket.objects.create(
        ticket=ticket, autor=actor, tipo=TipoMensaje.EVENTO, interno=interno, texto=texto
    )


def _guardar(ticket, *campos):
    ticket.save(update_fields=[*campos, "actualizado_en"])


# ---------- Cliente ----------

@transaction.atomic
def crear(cliente, *, categoria, asunto, mensaje, vehiculo=None):
    """Abre un ticket con su primer mensaje. Límite: 5 tickets sin resolver por cliente."""
    if categoria not in Categoria.values:
        raise ErrorTickets("Elige una categoría válida.")
    if vehiculo is not None and vehiculo.cliente_id != cliente.pk:
        raise ErrorTickets("Ese vehículo no es tuyo.")
    activos = Ticket.objects.filter(cliente=cliente, estado__in=ESTADOS_ACTIVOS).count()
    if activos >= TICKETS_ACTIVOS_MAXIMO:
        raise ErrorTickets(
            f"Ya tienes {activos} tickets sin resolver. Espera su respuesta o ciérralos antes de abrir otro."
        )
    _limite_mensajes(cliente.usuario)
    ticket = Ticket(cliente=cliente, vehiculo=vehiculo, categoria=categoria, asunto=(asunto or "").strip())
    ticket.save()
    MensajeTicket.objects.create(
        ticket=ticket, autor=cliente.usuario, tipo=TipoMensaje.CLIENTE, texto=(mensaje or "").strip()
    )
    intentar(avisos.avisar_nuevo, ticket)
    return ticket


@transaction.atomic
def responder_cliente(ticket_id, usuario, texto):
    ticket = _bloquear(ticket_id)
    _exigir_dueno(ticket, usuario)
    if ticket.estado == EstadoTicket.CERRADO:
        raise ErrorTickets("El ticket está cerrado. Si el problema continúa, abre uno nuevo.")
    _limite_mensajes(usuario)
    mensaje = MensajeTicket.objects.create(
        ticket=ticket, autor=usuario, tipo=TipoMensaje.CLIENTE, texto=(texto or "").strip()
    )
    if ticket.estado in (EstadoTicket.ESPERANDO, EstadoTicket.RESUELTO):
        if ticket.estado == EstadoTicket.RESUELTO:
            _evento(ticket, usuario, "El cliente reabrió el ticket.")
            ticket.resuelto_en = None
        ticket.estado = EstadoTicket.EN_PROCESO if ticket.asignado_a_id else EstadoTicket.ABIERTO
    ticket.ultima_actividad_en = timezone.now()
    _guardar(ticket, "estado", "resuelto_en", "ultima_actividad_en")
    intentar(avisos.avisar_respuesta_cliente, ticket, mensaje)
    return mensaje


@transaction.atomic
def cerrar_por_cliente(ticket_id, usuario):
    ticket = _bloquear(ticket_id)
    _exigir_dueno(ticket, usuario)
    if ticket.estado == EstadoTicket.CERRADO:
        raise ErrorTickets("El ticket ya está cerrado.")
    ahora = timezone.now()
    ticket.estado = EstadoTicket.CERRADO
    ticket.cerrado_en = ahora
    ticket.ultima_actividad_en = ahora
    _guardar(ticket, "estado", "cerrado_en", "ultima_actividad_en")
    _evento(ticket, usuario, "El cliente cerró el ticket.")
    return ticket


@transaction.atomic
def calificar(ticket_id, usuario, puntos, comentario=""):
    """El cliente califica la atención una sola vez, cuando el ticket está resuelto o cerrado."""
    ticket = _bloquear(ticket_id)
    _exigir_dueno(ticket, usuario)
    if ticket.estado not in (EstadoTicket.RESUELTO, EstadoTicket.CERRADO):
        raise ErrorTickets("Podrás calificar la atención cuando el ticket esté resuelto.")
    if ticket.calificacion is not None:
        raise ErrorTickets("Ya calificaste este ticket. ¡Gracias!")
    try:
        puntos = int(puntos)
    except (TypeError, ValueError):
        raise ErrorTickets("La calificación va de 1 a 5.")
    if not 1 <= puntos <= 5:
        raise ErrorTickets("La calificación va de 1 a 5.")
    ticket.calificacion = puntos
    ticket.comentario_calificacion = (comentario or "").strip()[:300]
    ticket.calificado_en = timezone.now()
    _guardar(ticket, "calificacion", "comentario_calificacion", "calificado_en")
    return ticket


# ---------- Equipo ----------

@transaction.atomic
def responder_personal(ticket_id, actor, texto, *, nota=False):
    """Respuesta pública (le avisa al cliente) o nota interna (solo la ve el equipo)."""
    _exigir_personal(actor)
    ticket = _bloquear(ticket_id)
    texto = (texto or "").strip()
    if nota:
        return MensajeTicket.objects.create(
            ticket=ticket, autor=actor, tipo=TipoMensaje.NOTA, interno=True, texto=texto
        )
    if ticket.estado == EstadoTicket.CERRADO:
        raise ErrorTickets("El ticket está cerrado. Reábrelo para responder.")
    mensaje = MensajeTicket.objects.create(ticket=ticket, autor=actor, tipo=TipoMensaje.PERSONAL, texto=texto)
    if ticket.asignado_a_id is None:
        ticket.asignado_a = actor
        _evento(ticket, actor, f"{actor.nombres} tomó el ticket.", interno=True)
    if ticket.estado in (EstadoTicket.ABIERTO, EstadoTicket.EN_PROCESO):
        ticket.estado = EstadoTicket.ESPERANDO
    ticket.ultima_actividad_en = timezone.now()
    _guardar(ticket, "estado", "asignado_a", "ultima_actividad_en")
    intentar(avisos.avisar_respuesta_personal, ticket, mensaje)
    return mensaje


@transaction.atomic
def cambiar_estado(ticket_id, actor, estado):
    _exigir_personal(actor)
    if estado not in EstadoTicket.values:
        raise ErrorTickets("Elige un estado válido.")
    ticket = _bloquear(ticket_id)
    if ticket.estado == estado:
        raise ErrorTickets("El ticket ya está en ese estado.")
    ahora = timezone.now()
    ticket.estado = estado
    if estado == EstadoTicket.RESUELTO:
        ticket.resuelto_en = ahora
        ticket.cerrado_en = None
    elif estado == EstadoTicket.CERRADO:
        ticket.cerrado_en = ahora
    else:
        ticket.resuelto_en = None
        ticket.cerrado_en = None
    if estado == EstadoTicket.EN_PROCESO and ticket.asignado_a_id is None:
        ticket.asignado_a = actor
        _evento(ticket, actor, f"{actor.nombres} tomó el ticket.", interno=True)
    ticket.ultima_actividad_en = ahora
    _guardar(ticket, "estado", "resuelto_en", "cerrado_en", "asignado_a", "ultima_actividad_en")
    _evento(ticket, actor, f"{actor.nombres} cambió el estado a «{EstadoTicket(estado).label}».")
    if estado in (EstadoTicket.RESUELTO, EstadoTicket.CERRADO):
        intentar(avisos.avisar_estado, ticket, estado)
    return ticket


@transaction.atomic
def cambiar_prioridad(ticket_id, actor, prioridad):
    _exigir_personal(actor)
    if prioridad not in Prioridad.values:
        raise ErrorTickets("Elige una prioridad válida.")
    ticket = _bloquear(ticket_id)
    if ticket.prioridad == prioridad:
        raise ErrorTickets("El ticket ya tiene esa prioridad.")
    ticket.prioridad = prioridad
    _guardar(ticket, "prioridad")
    _evento(ticket, actor, f"{actor.nombres} cambió la prioridad a «{Prioridad(prioridad).label}».", interno=True)
    return ticket


@transaction.atomic
def asignar(ticket_id, actor, destino):
    """destino=None deja el ticket sin responsable. El operador solo puede tomarlo o soltarlo; el administrador, asignarlo a cualquiera."""
    _exigir_personal(actor)
    ticket = _bloquear(ticket_id)
    administrador = _es_administrador(actor)
    if destino is not None:
        if not _es_personal(destino) or not destino.is_active:
            raise ErrorTickets("Solo se puede asignar a personal activo.")
        if destino.pk != actor.pk and not administrador:
            raise ErrorTickets("Solo un administrador puede asignar el ticket a otra persona.")
    else:
        if ticket.asignado_a_id is None:
            raise ErrorTickets("El ticket no tiene responsable.")
        if ticket.asignado_a_id != actor.pk and not administrador:
            raise ErrorTickets("Solo quien lo atiende, o un administrador, puede soltarlo.")
    if ticket.asignado_a_id == (destino.pk if destino else None):
        raise ErrorTickets("Esa persona ya es la responsable.")
    ticket.asignado_a = destino
    _guardar(ticket, "asignado_a")
    if destino is None:
        texto = f"{actor.nombres} dejó el ticket sin responsable."
    elif destino.pk == actor.pk:
        texto = f"{actor.nombres} tomó el ticket."
    else:
        texto = f"{actor.nombres} asignó el ticket a {destino.nombres}."
    _evento(ticket, actor, texto, interno=True)
    if destino is not None and destino.pk != actor.pk:
        intentar(avisos.avisar_asignacion, ticket, destino, actor)
    return ticket


def cerrar_resueltos_inactivos(ahora=None):
    """Cierra los tickets que llevan más de 7 días resueltos sin respuesta del cliente. Devuelve cuántos."""
    ahora = ahora or timezone.now()
    limite = ahora - timedelta(days=DIAS_AUTOCIERRE)
    cerrados = 0
    for ticket_id in list(
        Ticket.objects.filter(estado=EstadoTicket.RESUELTO, resuelto_en__lt=limite).values_list("pk", flat=True)
    ):
        with transaction.atomic():
            ticket = _bloquear(ticket_id)
            if ticket.estado != EstadoTicket.RESUELTO:
                continue
            ticket.estado = EstadoTicket.CERRADO
            ticket.cerrado_en = ahora
            _guardar(ticket, "estado", "cerrado_en")
            _evento(ticket, None, f"Cerrado automáticamente tras {DIAS_AUTOCIERRE} días sin respuesta.")
            cerrados += 1
    return cerrados
