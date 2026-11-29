from datetime import timedelta

from django.utils import timezone

from apps.core.services import plataforma
from apps.telemetria.models import Sincronizacion


def purgar_sincronizaciones(ahora=None):
    """Borra los registros de envíos más viejos que la retención configurada. Las alertas se conservan."""
    ahora = ahora or timezone.now()
    configuracion = plataforma.configuracion()
    dias = configuracion.retencion_sincronizaciones_dias if configuracion else 90
    borrados, _ = Sincronizacion.objects.filter(recibida_en__lt=ahora - timedelta(days=dias)).delete()
    return borrados
