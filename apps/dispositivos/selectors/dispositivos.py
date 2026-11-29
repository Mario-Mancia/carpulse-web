from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.dispositivos.models import Dispositivo, EstadoDispositivo, EventoDispositivo


def dispositivos_para_panel(busqueda="", estado="", lote=None):
    consulta = Dispositivo.objects.select_related("cliente", "lote").order_by("-creado_en", "-id")
    busqueda = (busqueda or "").strip()
    if busqueda:
        consulta = consulta.filter(
            Q(serial__icontains=busqueda)
            | Q(cliente__correo__icontains=busqueda)
            | Q(cliente__nombres__icontains=busqueda)
            | Q(cliente__apellidos__icontains=busqueda)
        )
    if estado == EstadoDispositivo.BLOQUEADO:
        consulta = consulta.filter(bloqueado=True)
    elif estado == EstadoDispositivo.VINCULADO:
        consulta = consulta.filter(bloqueado=False, cliente__isnull=False)
    elif estado == EstadoDispositivo.DISPONIBLE:
        consulta = consulta.filter(bloqueado=False, cliente__isnull=True)
    if lote:
        consulta = consulta.filter(lote=lote)
    return consulta


def resumen_dispositivos():
    ahora = timezone.now()
    return Dispositivo.objects.aggregate(
        total=Count("id"),
        disponibles=Count("id", filter=Q(bloqueado=False, cliente__isnull=True)),
        vinculados=Count("id", filter=Q(bloqueado=False, cliente__isnull=False)),
        bloqueados=Count("id", filter=Q(bloqueado=True)),
        activos_24h=Count("id", filter=Q(ultima_sincronizacion__gte=ahora - timedelta(hours=24))),
    )


def eventos_de(dispositivo, limite=50):
    return EventoDispositivo.objects.filter(dispositivo=dispositivo).select_related("actor", "cliente")[:limite]
