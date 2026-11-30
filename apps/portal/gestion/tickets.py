"""Tickets de soporte y retroalimentación para el equipo (operadores y administradores)."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from apps.core.utiles import mensaje_de
from apps.portal.gestion.tickets_forms import (
    AsignarForm,
    EstadoForm,
    FiltroTicketsForm,
    PrioridadForm,
    RespuestaPersonalForm,
)
from apps.portal.mixins import OperadorRequeridoMixin
from apps.tickets.selectors import tickets as selector
from apps.tickets.services import tickets as servicio
from apps.tickets.services.tickets import ErrorTickets
from apps.usuarios.constants import GRUPO_ADMINISTRADOR
from apps.usuarios.models import Usuario

POR_PAGINA = 25
ERRORES = (ErrorTickets, ValidationError)


class TicketsView(OperadorRequeridoMixin, View):
    template_name = "gestion/tickets/lista.html"

    def get(self, request):
        filtro = FiltroTicketsForm(request.GET or None, initial={"estado": "activos"})
        datos = filtro.cleaned_data if filtro.is_valid() else {}
        estado = datos.get("estado", "") if "estado" in request.GET else "activos"
        consulta = selector.para_gestion(
            request.user,
            q=datos.get("q", ""),
            estado=estado,
            prioridad=datos.get("prioridad", ""),
            categoria=datos.get("categoria", ""),
            asignacion=datos.get("asignacion", ""),
        )
        pagina = Paginator(consulta, POR_PAGINA).get_page(request.GET.get("pagina"))
        return render(
            request,
            self.template_name,
            {"filtro": filtro, "pagina": pagina, "resumen": selector.resumen_gestion()},
        )


class _TicketView(OperadorRequeridoMixin, View):
    template_name = "gestion/tickets/detalle.html"

    def cargar(self, pk):
        ticket = selector.ticket_para_gestion(pk)
        if ticket is None:
            raise Http404("Ticket no encontrado.")
        return ticket

    def contexto(self, request, ticket, **extra):
        es_administrador = request.user.tiene_algun_rol((GRUPO_ADMINISTRADOR,))
        datos = {
            "ticket": ticket,
            "mensajes": selector.mensajes_de(ticket, para_personal=True),
            "form_respuesta": RespuestaPersonalForm(),
            "form_estado": EstadoForm(initial={"estado": ticket.estado}),
            "form_prioridad": PrioridadForm(initial={"prioridad": ticket.prioridad}),
            "es_administrador": es_administrador,
            "personal": list(selector.personal_activo()) if es_administrador else [],
            "es_mio": ticket.asignado_a_id == request.user.pk,
        }
        datos.update(extra)
        return datos

    def volver(self, ticket):
        return redirect("gestion:ticket_detalle", pk=ticket.pk)


class TicketDetalleView(_TicketView):
    def get(self, request, pk):
        return render(request, self.template_name, self.contexto(request, self.cargar(pk)))


class TicketResponderView(_TicketView):
    def post(self, request, pk):
        ticket = self.cargar(pk)
        form = RespuestaPersonalForm(request.POST)
        nota = request.POST.get("accion") == "nota"
        if form.is_valid():
            try:
                servicio.responder_personal(ticket.pk, request.user, form.cleaned_data["texto"], nota=nota)
            except ERRORES as error:
                form.add_error(None, mensaje_de(error))
            else:
                messages.success(request, "Guardaste la nota interna." if nota else "Enviaste la respuesta al cliente.")
                return self.volver(ticket)
        return render(request, self.template_name, self.contexto(request, ticket, form_respuesta=form), status=400)


class _AccionView(_TicketView):
    """Cambios pequeños (estado, prioridad, responsable): solo POST; los errores vuelven como aviso."""

    formulario = None
    mensaje_ok = ""

    def ejecutar(self, request, ticket, datos):
        raise NotImplementedError

    def post(self, request, pk):
        ticket = self.cargar(pk)
        form = self.formulario(request.POST)
        if not form.is_valid():
            messages.error(request, "Elige una opción válida.")
            return self.volver(ticket)
        try:
            self.ejecutar(request, ticket, form.cleaned_data)
        except ERRORES as error:
            messages.error(request, mensaje_de(error))
        else:
            messages.success(request, self.mensaje_ok)
        return self.volver(ticket)


class TicketEstadoView(_AccionView):
    formulario = EstadoForm
    mensaje_ok = "Actualizamos el estado."

    def ejecutar(self, request, ticket, datos):
        servicio.cambiar_estado(ticket.pk, request.user, datos["estado"])


class TicketPrioridadView(_AccionView):
    formulario = PrioridadForm
    mensaje_ok = "Actualizamos la prioridad."

    def ejecutar(self, request, ticket, datos):
        servicio.cambiar_prioridad(ticket.pk, request.user, datos["prioridad"])


class TicketAsignarView(_AccionView):
    formulario = AsignarForm
    mensaje_ok = "Actualizamos el responsable."

    def ejecutar(self, request, ticket, datos):
        valor = (datos["asignado"] or "").strip()
        if valor == "":
            destino = None
        elif valor == "yo":
            destino = request.user
        elif valor.isdigit():
            destino = Usuario.objects.filter(pk=int(valor)).first()
            if destino is None:
                raise ErrorTickets("Esa persona no existe.")
        else:
            raise ErrorTickets("Elige una opción válida.")
        servicio.asignar(ticket.pk, request.user, destino)


class RetroalimentacionView(OperadorRequeridoMixin, View):
    template_name = "gestion/tickets/retroalimentacion.html"

    def get(self, request):
        pagina = Paginator(selector.calificados(), 15).get_page(request.GET.get("pagina"))
        return render(
            request,
            self.template_name,
            {"resumen": selector.retroalimentacion(), "pagina": pagina},
        )
