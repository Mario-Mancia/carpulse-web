from apps.core.admin_utils import registrar
from apps.tickets.models import MensajeTicket, Ticket

registrar(Ticket, search_fields=["asunto", "cliente__correo"], list_filter=["estado", "prioridad", "categoria"])
registrar(MensajeTicket, search_fields=["texto"])
