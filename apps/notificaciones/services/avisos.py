"""Genera los avisos: alertas nuevas del dispositivo, cambios del dispositivo y recordatorios de mantenimiento.

Los avisos nunca deben romper lo que los origina (una sincronización del dispositivo, un bloqueo, abrir el panel):
por eso se llaman con `intentar`, que registra el error y sigue.
"""
import logging
from collections import Counter

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.notificaciones.models import Nivel, TipoNotificacion
from apps.notificaciones.services.notificaciones import crear
from apps.telemetria.models import Severidad, TipoAlerta

registro = logging.getLogger(__name__)


def intentar(funcion, *args, **kwargs):
    """Ejecuta `funcion` en su propia transacción parcial; si falla, lo registra y devuelve None."""
    try:
        with transaction.atomic():
            return funcion(*args, **kwargs)
    except Exception:
        registro.exception("No se pudieron generar los avisos (%s)", getattr(funcion, "__name__", funcion))
        return None


def avisar_alertas_nuevas(vehiculo, sincronizacion, nuevas):
    """Un aviso por cada tipo de alerta (advertencia o crítica) que llegó nueva en la sincronización.

    `nuevas` son los diccionarios de las alertas recién guardadas. Las informativas no avisan.
    El correo solo se pide para las críticas y solo si la persona lo tiene activado.
    """
    cliente = vehiculo.cliente
    grupos = Counter((d["tipo"], d["severidad"]) for d in nuevas if d["severidad"] >= Severidad.ADVERTENCIA)
    if not grupos:
        return 0
    usuario = cliente.usuario
    enlace = reverse("customer:vehiculo_alertas", args=[vehiculo.pk])
    creadas = 0
    for (tipo, severidad), cantidad in sorted(grupos.items(), key=lambda par: (-par[0][1], par[0][0])):
        critica = severidad == Severidad.CRITICA
        nueva = crear(
            usuario,
            clave=f"sync:{sincronizacion.pk}:{tipo}:{severidad}",
            tipo=TipoNotificacion.ALERTA,
            nivel=Nivel.CRITICO if critica else Nivel.AVISO,
            titulo=f"{'Alerta crítica' if critica else 'Advertencia'} en {vehiculo.alias}",
            mensaje=f"{TipoAlerta(tipo).label}: {cantidad} {'aviso nuevo' if cantidad == 1 else 'avisos nuevos'}.",
            enlace=enlace,
            vehiculo=vehiculo,
            correo=critica and cliente.notificar_correo,
        )
        creadas += 1 if nueva else 0
    return creadas


def _marca():
    return int(timezone.now().timestamp() * 1000)


def avisar_bloqueo(dispositivo, motivo):
    cliente = dispositivo.cliente
    if cliente is None:
        return None
    return crear(
        cliente.usuario,
        clave=f"disp:{dispositivo.pk}:bloqueado:{_marca()}",
        tipo=TipoNotificacion.DISPOSITIVO,
        nivel=Nivel.AVISO,
        titulo="Tu dispositivo fue bloqueado",
        mensaje=f"Dispositivo {dispositivo.serial}. Motivo: {motivo}.",
        enlace=reverse("customer:panel"),
        correo=cliente.notificar_correo,
    )


def avisar_desbloqueo(dispositivo):
    cliente = dispositivo.cliente
    if cliente is None:
        return None
    return crear(
        cliente.usuario,
        clave=f"disp:{dispositivo.pk}:desbloqueado:{_marca()}",
        tipo=TipoNotificacion.DISPOSITIVO,
        nivel=Nivel.INFO,
        titulo="Tu dispositivo fue desbloqueado",
        mensaje=f"Dispositivo {dispositivo.serial}. Ya puede sincronizar de nuevo.",
        enlace=reverse("customer:panel"),
    )


def avisar_desvinculacion(cliente, dispositivo):
    return crear(
        cliente.usuario,
        clave=f"disp:{dispositivo.pk}:desvinculado:{_marca()}",
        tipo=TipoNotificacion.DISPOSITIVO,
        nivel=Nivel.INFO,
        titulo="Un dispositivo se desvinculó de tu cuenta",
        mensaje=f"Dispositivo {dispositivo.serial}. Si no lo esperabas, escríbenos desde Contacto.",
        enlace=reverse("customer:panel"),
    )
