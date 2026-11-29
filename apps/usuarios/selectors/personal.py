from django.db.models import Q

from apps.usuarios.constants import GRUPO_ADMINISTRADOR, GRUPO_OPERADOR, ROLES_PERSONAL
from apps.usuarios.models import Empleado

ETIQUETAS_ROL = {GRUPO_OPERADOR: "Operador", GRUPO_ADMINISTRADOR: "Administrador"}


def etiqueta_rol(rol):
    return ETIQUETAS_ROL.get(rol, "Sin rol")


def rol_de(usuario):
    """Rol de personal del usuario (Administrator tiene prioridad), o None."""
    nombres = {g.name for g in usuario.groups.all()} & set(ROLES_PERSONAL)
    if GRUPO_ADMINISTRADOR in nombres:
        return GRUPO_ADMINISTRADOR
    if GRUPO_OPERADOR in nombres:
        return GRUPO_OPERADOR
    return None


def empleados_para_panel(busqueda="", rol="", estado=""):
    consulta = (
        Empleado.objects.select_related("usuario__estado")
        .prefetch_related("usuario__groups")
        .order_by("usuario__correo")
    )
    busqueda = (busqueda or "").strip()
    if busqueda:
        consulta = consulta.filter(
            Q(usuario__correo__icontains=busqueda)
            | Q(usuario__nombres__icontains=busqueda)
            | Q(usuario__apellidos__icontains=busqueda)
            | Q(codigo_empleado__icontains=busqueda)
            | Q(cargo__icontains=busqueda)
        )
    if rol in ROLES_PERSONAL:
        consulta = consulta.filter(usuario__groups__name=rol)
    if str(estado).isdigit():
        consulta = consulta.filter(usuario__estado_id=int(estado))
    return consulta.distinct()


def anotar_roles(empleados):
    """Agrega .rol y .rol_etiqueta a cada empleado. Devuelve la lista."""
    lista = list(empleados)
    for empleado in lista:
        empleado.rol = rol_de(empleado.usuario)
        empleado.rol_etiqueta = etiqueta_rol(empleado.rol)
    return lista
