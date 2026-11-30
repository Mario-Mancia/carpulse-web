from django.core.management.base import BaseCommand

from apps.movil.servicios import tokens


class Command(BaseCommand):
    help = (
        "Borra las sesiones de la app móvil vencidas o cerradas hace más de 30 días. "
        "Conviene programarlo una vez al día."
    )

    def handle(self, *args, **opciones):
        self.stdout.write(f"Sesiones móviles eliminadas: {tokens.purgar()}")
