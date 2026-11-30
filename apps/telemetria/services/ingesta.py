"""Recibe lo que manda el dispositivo y lo guarda sin duplicar.

Contrato con el firmware (POST JSON):
    {"serial","boot","up","epoch","vin","yr","proto","mon","odo","events":[{"id","t","e","k","s","c","v"}]}
"odo" (kilometraje entero) es opcional: solo viaja si el vehículo lo expone. Un envío con "events" vacío es válido.
La respuesta lleva "accepted": los ids que el dispositivo ya puede borrar de su memoria.
Se confirman también los eventos repetidos y los inválidos que nunca podrían corregirse
(de lo contrario el dispositivo los reintentaría para siempre). Los inválidos se cuentan como descartados.
"""
import ipaddress
import math
import re
from datetime import datetime, timedelta, timezone as zona_utc

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.dispositivos.models import Dispositivo
from apps.notificaciones.services import avisos
from apps.telemetria.models import Alerta, Severidad, Sincronizacion, TipoAlerta
from apps.vehiculos.services import vehiculos as servicio_vehiculos

EPOCH_MINIMO = 1_700_000_000
EPOCH_MAXIMO = 4_102_444_800
ID_EVENTO = re.compile(r"^\d{1,10}-\d{1,10}$")
CARACTERES_NO_VALIDOS = re.compile(r"[^A-Za-z0-9_.\-]")
TOLERANCIA_FUTURO = timedelta(minutes=10)
LIMITE_VALOR = 1e9


class ErrorIngesta(Exception):
    def __init__(self, codigo, estado=400):
        super().__init__(codigo)
        self.codigo = codigo
        self.estado = estado


def _ip_valida(ip):
    try:
        return str(ipaddress.ip_address(ip)) if ip else None
    except ValueError:
        return None


def _entero(valor):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        return None
    return valor


def _numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    if not math.isfinite(valor) or abs(valor) > LIMITE_VALOR:
        return None
    return float(valor)


def _epoch_valido(valor):
    return valor if valor is not None and EPOCH_MINIMO <= valor <= EPOCH_MAXIMO else None


def _fecha(epoch):
    return datetime.fromtimestamp(epoch, tz=zona_utc.utc)


def _hora_del_evento(id_evento, crudo, boot, subida, epoch_envio, ahora):
    """Devuelve (fecha, exacta). Prioridad: epoch propio del evento; hora derivada del envío; hora de llegada."""
    propio = _epoch_valido(_entero(crudo.get("e")))
    if propio is not None and _fecha(propio) <= ahora + TOLERANCIA_FUTURO:
        return _fecha(propio), True

    t = _entero(crudo.get("t"))
    if (
        epoch_envio is not None
        and subida is not None
        and boot is not None
        and t is not None
        and t <= subida
        and int(id_evento.split("-")[0]) == boot
    ):
        derivada = _fecha(epoch_envio) - timedelta(milliseconds=subida - t)
        if derivada <= ahora + TOLERANCIA_FUTURO:
            return derivada, True
    return ahora, False


def _leer_evento(id_evento, crudo, boot, subida, epoch_envio, ahora):
    """Devuelve los campos de la Alerta, o None si el evento no se puede aceptar."""
    tipo = crudo.get("k")
    if tipo not in TipoAlerta.values:
        return None
    severidad = crudo.get("s")
    if isinstance(severidad, bool) or severidad not in Severidad.values:
        return None

    codigo = crudo.get("c")
    codigo = CARACTERES_NO_VALIDOS.sub("", codigo)[:8] if isinstance(codigo, str) else ""

    valores = crudo.get("v")
    valores = valores[:3] if isinstance(valores, list) else []
    valores = [_numero(v) for v in valores] + [None] * (3 - len(valores))

    ocurrida_en, exacta = _hora_del_evento(id_evento, crudo, boot, subida, epoch_envio, ahora)
    return {
        "id_evento": id_evento,
        "tipo": tipo,
        "severidad": int(severidad),
        "codigo": codigo or None,
        "valor_1": valores[0],
        "valor_2": valores[1],
        "valor_3": valores[2],
        "ocurrida_en": ocurrida_en,
        "hora_exacta": exacta,
    }


def _maximo_eventos():
    return getattr(settings, "API_SYNC_MAX_EVENTOS", 50)


@transaction.atomic
def procesar_sincronizacion(dispositivo, carga, ip=None, ahora=None):
    """Guarda un envío del dispositivo. Devuelve {"accepted": [...], "nuevos", "duplicados", "descartados"}."""
    ahora = ahora or timezone.now()
    if not isinstance(carga, dict) or not isinstance(carga.get("events"), list):
        raise ErrorIngesta("formato_invalido")
    eventos = carga["events"]
    if len(eventos) > _maximo_eventos():
        raise ErrorIngesta("demasiados_eventos", estado=413)

    boot = _entero(carga.get("boot"))
    subida = _entero(carga.get("up"))
    epoch_envio = _epoch_valido(_entero(carga.get("epoch")))

    listos = {}
    aceptados = []
    descartados = 0
    repetidos_en_envio = 0
    for crudo in eventos:
        id_evento = crudo.get("id") if isinstance(crudo, dict) else None
        if not isinstance(id_evento, str) or len(id_evento) > 15 or not ID_EVENTO.match(id_evento):
            descartados += 1  # sin id válido no se puede confirmar
            continue
        if id_evento in listos or id_evento in aceptados:
            repetidos_en_envio += 1
            continue
        datos = _leer_evento(id_evento, crudo, boot, subida, epoch_envio, ahora)
        aceptados.append(id_evento)
        if datos is None:
            descartados += 1
        else:
            listos[id_evento] = datos

    vehiculo = servicio_vehiculos.crear_para_dispositivo(dispositivo)
    existentes = set(
        Alerta.objects.filter(dispositivo=dispositivo, id_evento__in=list(listos)).values_list("id_evento", flat=True)
    )
    nuevos = [datos for id_evento, datos in listos.items() if id_evento not in existentes]
    duplicados = len(existentes) + repetidos_en_envio

    sincronizacion = Sincronizacion.objects.create(
        dispositivo=dispositivo,
        arranque=boot,
        uptime_ms=subida,
        epoch_dispositivo=epoch_envio,
        eventos_recibidos=len(eventos),
        eventos_nuevos=len(nuevos),
        eventos_duplicados=duplicados,
        eventos_descartados=descartados,
        ip=_ip_valida(ip),
    )
    Alerta.objects.bulk_create(
        [Alerta(dispositivo=dispositivo, vehiculo=vehiculo, sincronizacion=sincronizacion, **d) for d in nuevos],
        ignore_conflicts=True,
    )
    if nuevos:
        avisos.intentar(avisos.avisar_alertas_nuevas, vehiculo, sincronizacion, nuevos)
    Dispositivo.objects.filter(pk=dispositivo.pk).update(ultima_sincronizacion=ahora, actualizado_en=ahora)
    servicio_vehiculos.aplicar_reporte(
        vehiculo,
        vin=carga.get("vin"),
        anio=carga.get("yr"),
        protocolo=carga.get("proto"),
        monitores=carga.get("mon"),
        odometro=carga.get("odo"),
        ahora=ahora,
    )
    return {
        "accepted": aceptados,
        "nuevos": len(nuevos),
        "duplicados": duplicados,
        "descartados": descartados,
    }
