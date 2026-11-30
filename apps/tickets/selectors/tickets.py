"""Consultas de tickets para el cliente y para el equipo."""
import re

from django.db.models import Avg, Count, Q

from apps.tickets.models import ESTADOS_ACTIVOS, ESTADOS_SIN_CERRAR, EstadoTicket, MensajeTicket, Ticket
from apps.usuarios.constants import ESTADO_ACTIVO, ROLES_PERSONAL
from apps.usuarios.models import Usuario


# ---------- Cliente ----------

def de_cliente(cliente, filtro="activos"):
    """Tickets del cliente: 'activos' (sin cerrar), 'cerrados' o 'todos'."""
    consulta = Ticket.objects.filter(cliente=cliente).select_related("vehiculo", "asignado_a")
    if filtro == "cerrados":
        return consulta.filter(estado=EstadoTicket.CERRADO)
    if filtro == "todos":
        return consulta
    return consulta.filter(estado__in=ESTADOS_SIN_CERRAR)


def ticket_de_cliente(cliente, pk):
    """El ticket del cliente, o None (nunca el de otro cliente)."""
    return (
        Ticket.objects.filter(cliente=cliente, pk=pk)
        .select_related("cliente__usuario", "vehiculo", "asignado_a")
        .first()
    )


def mensajes_de(ticket, para_personal):
    """La conversación en orden. El cliente no ve las notas internas ni los eventos internos."""
    consulta = MensajeTicket.objects.filter(ticket=ticket).select_related("autor")
    if not para_personal:
        consulta = consulta.filter(interno=False)
    return list(consulta)


# ---------- Equipo ----------

def personal_activo():
    """Cuentas del equipo que pueden atender tickets."""
    return (
        Usuario.objects.filter(is_active=True, estado_id=ESTADO_ACTIVO)
        .filter(Q(groups__name__in=ROLES_PERSONAL) | Q(is_superuser=True))
        .exclude(empleado__activo=False)
        .distinct()
        .order_by("nombres", "apellidos", "pk")
    )


def ticket_para_gestion(pk):
    return (
        Ticket.objects.filter(pk=pk)
        .select_related("cliente__usuario", "vehiculo", "asignado_a")
        .first()
    )


def _numero_de(texto):
    """'T-00012', '#12' o '12' -> 12; cualquier otra cosa -> None."""
    coincide = re.fullmatch(r"[Tt#\-\s]*0*(\d{1,9})", texto or "")
    return int(coincide.group(1)) if coincide else None


def para_gestion(usuario, q="", estado="activos", prioridad="", asignacion="", categoria=""):
    consulta = Ticket.objects.select_related("cliente", "asignado_a", "vehiculo")
    if estado == "activos":
        consulta = consulta.filter(estado__in=ESTADOS_SIN_CERRAR)
    elif estado in EstadoTicket.values:
        consulta = consulta.filter(estado=estado)
    if prioridad:
        consulta = consulta.filter(prioridad=prioridad)
    if categoria:
        consulta = consulta.filter(categoria=categoria)
    if asignacion == "mios":
        consulta = consulta.filter(asignado_a=usuario)
    elif asignacion == "sin_asignar":
        consulta = consulta.filter(asignado_a__isnull=True)
    q = (q or "").strip()
    if q:
        condicion = (
            Q(asunto__icontains=q)
            | Q(cliente__correo__icontains=q)
            | Q(cliente__nombres__icontains=q)
            | Q(cliente__apellidos__icontains=q)
        )
        numero = _numero_de(q)
        if numero is not None:
            condicion |= Q(pk=numero)
        consulta = consulta.filter(condicion)
    return consulta


def resumen_gestion():
    return Ticket.objects.aggregate(
        sin_asignar=Count("id", filter=Q(estado__in=ESTADOS_ACTIVOS, asignado_a__isnull=True)),
        abiertos=Count("id", filter=Q(estado=EstadoTicket.ABIERTO)),
        en_proceso=Count("id", filter=Q(estado=EstadoTicket.EN_PROCESO)),
        esperando=Count("id", filter=Q(estado=EstadoTicket.ESPERANDO)),
        resueltos=Count("id", filter=Q(estado=EstadoTicket.RESUELTO)),
        total=Count("id"),
    )


def retroalimentacion():
    """Cifras de satisfacción de los tickets que el cliente calificó."""
    calificados = Ticket.objects.filter(calificacion__isnull=False)
    base = calificados.aggregate(total=Count("id"), promedio=Avg("calificacion"))
    total = base["total"] or 0
    por_puntos = dict(calificados.order_by().values_list("calificacion").annotate(n=Count("id")))
    distribucion = [
        {
            "puntos": puntos,
            "cantidad": por_puntos.get(puntos, 0),
            "porcentaje": round(100 * por_puntos.get(puntos, 0) / total) if total else 0,
        }
        for puntos in (5, 4, 3, 2, 1)
    ]
    satisfechos = por_puntos.get(4, 0) + por_puntos.get(5, 0)
    return {
        "total": total,
        "promedio": round(base["promedio"], 1) if base["promedio"] is not None else None,
        "promedio_texto": f"{base['promedio']:.1f}" if base["promedio"] is not None else "—",
        "satisfechos": round(100 * satisfechos / total) if total else None,
        "satisfechos_texto": f"{round(100 * satisfechos / total)}%" if total else "—",
        "distribucion": distribucion,
        "sin_calificar": Ticket.objects.filter(
            estado__in=(EstadoTicket.RESUELTO, EstadoTicket.CERRADO), calificacion__isnull=True
        ).count(),
    }


def calificados():
    return (
        Ticket.objects.filter(calificacion__isnull=False)
        .select_related("cliente", "asignado_a")
        .order_by("-calificado_en", "-id")
    )
