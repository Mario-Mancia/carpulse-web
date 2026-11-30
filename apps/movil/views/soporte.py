"""Soporte: abrir tickets, conversar con el equipo, cerrarlos y calificar la atención."""
from django.core.exceptions import ValidationError

from apps.core.utiles import mensaje_de
from apps.movil import errores
from apps.movil.base import VistaApi
from apps.movil.errores import validar
from apps.movil.respuestas import pagina_de, responder
from apps.movil.serializadores import ticket_de
from apps.portal.customer.soporte_forms import CalificarForm, RespuestaForm, TicketNuevoForm
from apps.tickets.selectors import tickets as selector
from apps.tickets.services import tickets as servicio
from apps.tickets.services.tickets import ErrorTickets

POR_PAGINA = 15
ERRORES = (ErrorTickets, ValidationError)
FILTROS = {"activos": "Sin cerrar", "cerrados": "Cerrados", "todos": "Todos"}


def _regla(error):
    return errores.regla(mensaje_de(error))


class VistaTicket(VistaApi):
    def cargar(self, request, pk):
        ticket = selector.ticket_de_cliente(request.cliente, pk)
        if ticket is None:
            raise errores.no_encontrado("Ticket no encontrado.")
        return ticket

    def completo(self, request, pk, estado=200):
        """El ticket con toda su conversación (se relee para devolverlo tal como quedó)."""
        ticket = self.cargar(request, pk)
        mensajes = selector.mensajes_de(ticket, para_personal=False)
        return responder({"ticket": ticket_de(ticket, request.usuario, mensajes)}, estado)


class TicketsView(VistaApi):
    def get(self, request):
        filtro = request.GET.get("filtro")
        filtro = filtro if filtro in FILTROS else "activos"
        datos = pagina_de(
            request,
            selector.de_cliente(request.cliente, filtro),
            lambda ticket: ticket_de(ticket),
            por_pagina=POR_PAGINA,
        )
        datos["filtro"] = filtro
        datos["filtros"] = [{"valor": valor, "texto": texto} for valor, texto in FILTROS.items()]
        return responder(datos)

    def post(self, request):
        cliente = request.cliente
        datos = validar(TicketNuevoForm(self.cuerpo(request), cliente=cliente))
        try:
            ticket = servicio.crear(
                cliente,
                categoria=datos["categoria"],
                asunto=datos["asunto"],
                mensaje=datos["mensaje"],
                vehiculo=datos["vehiculo"],
            )
        except ERRORES as error:
            raise _regla(error)
        mensajes = selector.mensajes_de(ticket, para_personal=False)
        return responder({"ticket": ticket_de(ticket, request.usuario, mensajes)}, 201)


class TicketDetalleView(VistaTicket):
    def get(self, request, pk):
        return self.completo(request, pk)


class TicketResponderView(VistaTicket):
    def post(self, request, pk):
        ticket = self.cargar(request, pk)
        datos = validar(RespuestaForm(self.cuerpo(request)))
        try:
            servicio.responder_cliente(ticket.pk, request.usuario, datos["texto"])
        except ERRORES as error:
            raise _regla(error)
        return self.completo(request, pk, 201)


class TicketCerrarView(VistaTicket):
    def post(self, request, pk):
        ticket = self.cargar(request, pk)
        try:
            servicio.cerrar_por_cliente(ticket.pk, request.usuario)
        except ERRORES as error:
            raise _regla(error)
        return self.completo(request, pk)


class TicketCalificarView(VistaTicket):
    def post(self, request, pk):
        ticket = self.cargar(request, pk)
        datos = validar(CalificarForm(self.cuerpo(request)))
        try:
            servicio.calificar(ticket.pk, request.usuario, datos["puntos"], datos["comentario"])
        except ERRORES as error:
            raise _regla(error)
        return self.completo(request, pk)
