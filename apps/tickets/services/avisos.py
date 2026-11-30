"""Notificaciones de los tickets. Siempre se llaman con apps.notificaciones.services.avisos.intentar."""
from django.urls import reverse
from django.utils import timezone

from apps.notificaciones.models import Nivel, TipoNotificacion
from apps.notificaciones.services.notificaciones import crear
from apps.tickets.selectors.tickets import personal_activo

LIMITE_DESTINATARIOS = 50


def _marca():
    return int(timezone.now().timestamp() * 1000)


def _enlace_gestion(ticket):
    return reverse("gestion:ticket_detalle", args=[ticket.pk])


def _enlace_cliente(ticket):
    return reverse("customer:ticket_detalle", args=[ticket.pk])


def _al_personal(destinatarios, ticket, *, clave, nivel, titulo, mensaje):
    creadas = 0
    for usuario in destinatarios:
        nueva = crear(
            usuario,
            clave=clave,
            tipo=TipoNotificacion.TICKET,
            nivel=nivel,
            titulo=titulo,
            mensaje=mensaje,
            enlace=_enlace_gestion(ticket),
        )
        creadas += 1 if nueva else 0
    return creadas


def avisar_nuevo(ticket):
    """Un ticket nuevo avisa a todo el equipo activo."""
    return _al_personal(
        list(personal_activo()[:LIMITE_DESTINATARIOS]),
        ticket,
        clave=f"tck:{ticket.pk}:nuevo",
        nivel=Nivel.INFO,
        titulo=f"Ticket nuevo {ticket.numero}",
        mensaje=f"{ticket.cliente.nombre_visible}: {ticket.asunto}",
    )


def avisar_respuesta_cliente(ticket, mensaje):
    """Si el ticket tiene responsable, avisa a esa persona; si no, a todo el equipo."""
    if ticket.asignado_a_id and ticket.asignado_a.is_active:
        destinatarios = [ticket.asignado_a]
    else:
        destinatarios = list(personal_activo()[:LIMITE_DESTINATARIOS])
    return _al_personal(
        destinatarios,
        ticket,
        clave=f"tck:{ticket.pk}:cli:{mensaje.pk}",
        nivel=Nivel.INFO,
        titulo=f"Respuesta del cliente en {ticket.numero}",
        mensaje=f"{ticket.cliente.nombre_visible}: {ticket.asunto}",
    )


def avisar_respuesta_personal(ticket, mensaje):
    """La respuesta del equipo avisa al cliente, también por correo si lo tiene activado."""
    cliente = ticket.cliente
    return crear(
        cliente.usuario,
        clave=f"tck:{ticket.pk}:eq:{mensaje.pk}",
        tipo=TipoNotificacion.TICKET,
        nivel=Nivel.AVISO,
        titulo=f"Respondimos tu ticket {ticket.numero}",
        mensaje=ticket.asunto,
        enlace=_enlace_cliente(ticket),
        correo=cliente.notificar_correo,
    )


def avisar_estado(ticket, estado):
    """Resuelto o cerrado por el equipo: avisa al cliente (sin correo)."""
    resuelto = estado == "resuelto"
    return crear(
        ticket.cliente.usuario,
        clave=f"tck:{ticket.pk}:estado:{estado}:{_marca()}",
        tipo=TipoNotificacion.TICKET,
        nivel=Nivel.INFO,
        titulo=f"Tu ticket {ticket.numero} fue {'resuelto' if resuelto else 'cerrado'}",
        mensaje=f"{ticket.asunto}. {'Cuéntanos qué tal fue la atención.' if resuelto else 'Si lo necesitas, abre uno nuevo.'}",
        enlace=_enlace_cliente(ticket),
    )


def avisar_asignacion(ticket, destino, actor):
    return crear(
        destino,
        clave=f"tck:{ticket.pk}:asig:{destino.pk}:{_marca()}",
        tipo=TipoNotificacion.TICKET,
        nivel=Nivel.INFO,
        titulo=f"Te asignaron el ticket {ticket.numero}",
        mensaje=f"{actor.nombres} te asignó: {ticket.asunto}",
        enlace=_enlace_gestion(ticket),
    )
