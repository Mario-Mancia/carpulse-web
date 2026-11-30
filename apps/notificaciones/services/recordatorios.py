"""Avisos de los recordatorios de mantenimiento (Próximo / Vencido)."""
from django.core.cache import cache
from django.urls import reverse

from apps.control.presentacion import anotar_estados
from apps.control.selectors.control import estados_recordatorios
from apps.notificaciones.models import Nivel, Notificacion, TipoNotificacion
from apps.notificaciones.services.notificaciones import crear
from apps.vehiculos.models import Vehiculo
from apps.vehiculos.selectors.vehiculos import vehiculos_de

MINUTOS_ENTRE_REVISIONES = 15


def revisar_vehiculo(vehiculo, cliente=None, hoy=None):
    """Crea un aviso por cada recordatorio Próximo o Vencido que aún no avisó. Devuelve cuántos creó.

    La clave lleva el estado y el último servicio: avisa una vez por estado, y vuelve a avisar solo si el estado
    cambia (de Próximo a Vencido) o si el cliente hizo el servicio y vuelve a tocar.
    """
    cliente = cliente or vehiculo.cliente
    pendientes = [e for e in estados_recordatorios(vehiculo, hoy) if e.estado in ("vencido", "proximo")]
    if not pendientes:
        return 0
    anotar_estados(pendientes, cliente)
    enlace = reverse("customer:recordatorios", args=[vehiculo.pk])
    claves = [f"rec:{e.recordatorio.pk}:{e.estado}:{e.ultimo.pk if e.ultimo else 0}" for e in pendientes]
    ya_avisadas = set(
        Notificacion.objects.filter(usuario=cliente.usuario, clave__in=claves).values_list("clave", flat=True)
    )
    creadas = 0
    for e, clave in zip(pendientes, claves):
        if clave in ya_avisadas:
            continue
        vencido = e.estado == "vencido"
        nueva = crear(
            cliente.usuario,
            clave=clave,
            tipo=TipoNotificacion.RECORDATORIO,
            nivel=Nivel.AVISO if vencido else Nivel.INFO,
            titulo=f"{e.recordatorio.get_tipo_display()}: {'vencido' if vencido else 'próximo'}",
            mensaje=f"{vehiculo.alias}. {e.detalle[:1].upper()}{e.detalle[1:]}.",
            enlace=enlace,
            vehiculo=vehiculo,
            correo=vencido and cliente.notificar_correo,
        )
        creadas += 1 if nueva else 0
    return creadas


def revisar_cliente(cliente, hoy=None):
    return sum(revisar_vehiculo(v, cliente=cliente, hoy=hoy) for v in vehiculos_de(cliente))


def revisar_si_toca(cliente):
    """Como revisar_cliente, pero a lo sumo una vez cada 15 minutos por cliente. None si todavía no tocaba."""
    if not cache.add(f"notif:revision:{cliente.pk}", 1, MINUTOS_ENTRE_REVISIONES * 60):
        return None
    return revisar_cliente(cliente)


def revisar_todos(hoy=None):
    """Revisa todos los vehículos activos con algún recordatorio activo. Devuelve cuántos avisos creó."""
    vehiculos = (
        Vehiculo.objects.filter(activo=True, recordatorios__activo=True)
        .select_related("cliente__usuario")
        .distinct()
    )
    return sum(revisar_vehiculo(v, hoy=hoy) for v in vehiculos.iterator())
