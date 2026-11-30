"""Soporte del cliente: abrir tickets, conversar con el equipo, cerrarlos y calificar la atención."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from apps.clientes.services.clientes import asegurar_cliente
from apps.core.utiles import mensaje_de
from apps.portal.customer.soporte_forms import CalificarForm, RespuestaForm, TicketNuevoForm
from apps.portal.mixins import ClienteRequeridoMixin
from apps.tickets.models import EstadoTicket
from apps.tickets.selectors import tickets as selector
from apps.tickets.services import tickets as servicio
from apps.tickets.services.tickets import ErrorTickets

POR_PAGINA = 15
ERRORES = (ErrorTickets, ValidationError)
FILTROS = {"activos": "Sin cerrar", "cerrados": "Cerrados", "todos": "Todos"}


class _TicketView(ClienteRequeridoMixin, View):
    """Base: carga el ticket del cliente que inició sesión (404 si es de otro)."""

    def cargar(self, request, pk):
        cliente = asegurar_cliente(request.user)
        ticket = selector.ticket_de_cliente(cliente, pk)
        if ticket is None:
            raise Http404("Ticket no encontrado.")
        return cliente, ticket

    def contexto(self, ticket, **extra):
        datos = {
            "ticket": ticket,
            "mensajes": selector.mensajes_de(ticket, para_personal=False),
            "form_respuesta": RespuestaForm(),
            "form_calificar": CalificarForm(),
            "puede_responder": ticket.estado != EstadoTicket.CERRADO,
        }
        datos.update(extra)
        return datos


class SoporteView(ClienteRequeridoMixin, View):
    template_name = "customer/soporte/lista.html"

    def get(self, request):
        cliente = asegurar_cliente(request.user)
        filtro = request.GET.get("filtro")
        filtro = filtro if filtro in FILTROS else "activos"
        pagina = Paginator(selector.de_cliente(cliente, filtro), POR_PAGINA).get_page(request.GET.get("pagina"))
        return render(request, self.template_name, {"pagina": pagina, "filtro": filtro, "filtros": FILTROS})


class TicketNuevoView(ClienteRequeridoMixin, View):
    template_name = "customer/soporte/nuevo.html"

    def get(self, request):
        cliente = asegurar_cliente(request.user)
        return render(request, self.template_name, {"form": TicketNuevoForm(cliente=cliente)})

    def post(self, request):
        cliente = asegurar_cliente(request.user)
        form = TicketNuevoForm(request.POST, cliente=cliente)
        if form.is_valid():
            datos = form.cleaned_data
            try:
                ticket = servicio.crear(
                    cliente,
                    categoria=datos["categoria"],
                    asunto=datos["asunto"],
                    mensaje=datos["mensaje"],
                    vehiculo=datos["vehiculo"],
                )
            except ERRORES as error:
                form.add_error(None, mensaje_de(error))
            else:
                messages.success(request, f"Abrimos tu ticket {ticket.numero}. Te avisaremos cuando respondamos.")
                return redirect("customer:ticket_detalle", pk=ticket.pk)
        return render(request, self.template_name, {"form": form}, status=400)


class TicketDetalleView(_TicketView):
    template_name = "customer/soporte/detalle.html"

    def get(self, request, pk):
        _, ticket = self.cargar(request, pk)
        return render(request, self.template_name, self.contexto(ticket))


class TicketResponderView(_TicketView):
    template_name = "customer/soporte/detalle.html"

    def post(self, request, pk):
        _, ticket = self.cargar(request, pk)
        form = RespuestaForm(request.POST)
        if form.is_valid():
            try:
                servicio.responder_cliente(ticket.pk, request.user, form.cleaned_data["texto"])
            except ERRORES as error:
                form.add_error(None, mensaje_de(error))
            else:
                messages.success(request, "Enviamos tu respuesta.")
                return redirect("customer:ticket_detalle", pk=ticket.pk)
        return render(request, self.template_name, self.contexto(ticket, form_respuesta=form), status=400)


class TicketCerrarView(_TicketView):
    def post(self, request, pk):
        _, ticket = self.cargar(request, pk)
        try:
            servicio.cerrar_por_cliente(ticket.pk, request.user)
        except ERRORES as error:
            messages.error(request, mensaje_de(error))
        else:
            messages.success(request, "Cerraste el ticket.")
        return redirect("customer:ticket_detalle", pk=ticket.pk)


class TicketCalificarView(_TicketView):
    template_name = "customer/soporte/detalle.html"

    def post(self, request, pk):
        _, ticket = self.cargar(request, pk)
        form = CalificarForm(request.POST)
        if form.is_valid():
            try:
                servicio.calificar(ticket.pk, request.user, form.cleaned_data["puntos"], form.cleaned_data["comentario"])
            except ERRORES as error:
                messages.error(request, mensaje_de(error))
            else:
                messages.success(request, "¡Gracias por calificar la atención!")
            return redirect("customer:ticket_detalle", pk=ticket.pk)
        return render(request, self.template_name, self.contexto(ticket, form_calificar=form), status=400)
