from django.core.management.base import BaseCommand

from apps.notificaciones.services import correo, notificaciones, recordatorios
from apps.tickets.services import tickets


class Command(BaseCommand):
    help = (
        "Revisa los recordatorios de mantenimiento, cierra los tickets resueltos sin respuesta, envía por correo "
        "los avisos pendientes y borra los avisos viejos. "
        "Conviene programarlo cada 15 minutos."
    )

    def add_arguments(self, parser):
        parser.add_argument("--sin-recordatorios", action="store_true", help="No revisar los recordatorios.")
        parser.add_argument("--sin-tickets", action="store_true", help="No cerrar tickets resueltos inactivos.")
        parser.add_argument("--sin-correo", action="store_true", help="No enviar correos.")
        parser.add_argument("--sin-limpieza", action="store_true", help="No borrar avisos viejos.")

    def handle(self, *args, **opciones):
        if not opciones["sin_recordatorios"]:
            self.stdout.write(f"Avisos de recordatorios creados: {recordatorios.revisar_todos()}")
        if not opciones["sin_tickets"]:
            self.stdout.write(f"Tickets cerrados automáticamente: {tickets.cerrar_resueltos_inactivos()}")
        if not opciones["sin_correo"]:
            enviados, fallidos = correo.enviar_pendientes()
            self.stdout.write(f"Correos enviados: {enviados} (fallidos: {fallidos})")
        if not opciones["sin_limpieza"]:
            self.stdout.write(f"Avisos eliminados: {notificaciones.purgar()}")
