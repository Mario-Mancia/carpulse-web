from django.db.models import Q

from apps.auditoria.acciones import ETIQUETAS
from apps.auditoria.models import Registro


def registros_para_panel(busqueda="", accion=""):
    consulta = Registro.objects.all()
    busqueda = (busqueda or "").strip()
    if busqueda:
        consulta = consulta.filter(
            Q(actor_correo__icontains=busqueda) | Q(objeto_texto__icontains=busqueda) | Q(detalle__icontains=busqueda)
        )
    if accion in ETIQUETAS:
        consulta = consulta.filter(accion=accion)
    return consulta


def ultimo_registro(accion, objeto_tipo, objeto_id):
    return Registro.objects.filter(accion=accion, objeto_tipo=objeto_tipo, objeto_id=str(objeto_id)).first()
