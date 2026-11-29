from apps.core.admin_utils import registrar
from apps.dispositivos.models import Dispositivo, EventoDispositivo, LoteTarjetas

registrar(LoteTarjetas, Dispositivo, EventoDispositivo)
