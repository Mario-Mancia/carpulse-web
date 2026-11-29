from django.core.management.base import BaseCommand

from apps.telemetria.services.mantenimiento import purgar_sincronizaciones


class Command(BaseCommand):
    help = "Borra los registros de sincronización más viejos que la retención configurada (las alertas se conservan)."

    def handle(self, *args, **opciones):
        borrados = purgar_sincronizaciones()
        self.stdout.write(f"Registros de sincronización eliminados: {borrados}")
