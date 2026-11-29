from django.db.models import Count, Q

from apps.clientes.models import Cliente
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_PENDIENTE, ESTADO_SUSPENDIDO


def clientes_para_panel(busqueda="", estado=""):
    consulta = (
        Cliente.objects.select_related("usuario__estado")
        .annotate(num_dispositivos=Count("dispositivos", distinct=True))
        .order_by("-creado_en", "-id")
    )
    busqueda = (busqueda or "").strip()
    if busqueda:
        consulta = consulta.filter(
            Q(correo__icontains=busqueda)
            | Q(nombres__icontains=busqueda)
            | Q(apellidos__icontains=busqueda)
            | Q(telefono__icontains=busqueda)
        )
    if str(estado).isdigit():
        consulta = consulta.filter(usuario__estado_id=int(estado))
    return consulta


def resumen_clientes():
    return Cliente.objects.aggregate(
        total=Count("id"),
        activos=Count("id", filter=Q(usuario__estado_id=ESTADO_ACTIVO)),
        suspendidos=Count("id", filter=Q(usuario__estado_id=ESTADO_SUSPENDIDO)),
        pendientes=Count("id", filter=Q(usuario__estado_id=ESTADO_PENDIENTE)),
    )
