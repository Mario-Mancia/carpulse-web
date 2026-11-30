from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.services import plataforma
from apps.core.validators import validar_codigo
from apps.dispositivos.models import Dispositivo, EventoDispositivo, LoteTarjetas, TipoEvento
from apps.dispositivos.services import tarjetas
from apps.notificaciones.services import avisos
from apps.usuarios.constants import GRUPO_ADMINISTRADOR
from apps.vehiculos.services import vehiculos as servicio_vehiculos

MENSAJE_TARJETA_INVALIDA = "La tarjeta no es válida o ya fue utilizada."


class ErrorDispositivos(Exception):
    pass


def _evento(dispositivo, tipo, actor=None, cliente=None, nota=None):
    return EventoDispositivo.objects.create(
        dispositivo=dispositivo, tipo=tipo, actor=actor, cliente=cliente, nota=nota
    )


@transaction.atomic
def crear_lote(*, nombre, cantidad, actor=None, notas="", serial_manual=None):
    """Crea un lote y sus tarjetas. Devuelve (lote, [(serial, codigo_en_claro), ...]).

    Los códigos en claro solo existen en esta respuesta: en la base queda únicamente su huella.
    """
    serial_manual = tarjetas.normalizar_serial(serial_manual)
    if serial_manual and cantidad != 1:
        raise ErrorDispositivos("El serial manual solo se puede usar cuando la cantidad es 1.")

    lote = LoteTarjetas(nombre=nombre, cantidad=cantidad, notas=notas or None, creado_por=actor)
    lote.save()

    if serial_manual:
        try:
            validar_codigo(serial_manual)
        except ValidationError as error:
            raise ErrorDispositivos("; ".join(error.messages)) from error
        if Dispositivo.objects.filter(serial=serial_manual).exists():
            raise ErrorDispositivos("Ya existe un dispositivo con ese serial.")
        seriales = [serial_manual]
    else:
        seriales = set()
        while len(seriales) < cantidad:
            seriales.add(tarjetas.generar_serial())
            if len(seriales) == cantidad:
                existentes = set(Dispositivo.objects.filter(serial__in=seriales).values_list("serial", flat=True))
                seriales -= existentes
        seriales = sorted(seriales)

    resultado = []
    objetos = []
    for serial in seriales:
        codigo = tarjetas.generar_codigo()
        resultado.append((serial, codigo))
        objetos.append(Dispositivo(serial=serial, codigo_hash=tarjetas.hash_codigo(codigo), lote=lote))
    creados = Dispositivo.objects.bulk_create(objetos)
    EventoDispositivo.objects.bulk_create(
        [EventoDispositivo(dispositivo=d, tipo=TipoEvento.GENERADO, actor=actor, nota=lote.nombre) for d in creados]
    )
    return lote, resultado


def verificar_credencial(serial, codigo):
    """Devuelve el Dispositivo si serial y código son correctos; si no, None.

    Comparación en tiempo constante. NO mira si está bloqueado o vinculado: eso lo decide quien llama.
    """
    dispositivo = Dispositivo.objects.filter(serial=tarjetas.normalizar_serial(serial)).first()
    if dispositivo is None:
        tarjetas.codigos_coinciden("0" * 64, codigo)  # mismo trabajo: no delata si el serial existe
        return None
    if not tarjetas.codigos_coinciden(dispositivo.codigo_hash, codigo):
        return None
    return dispositivo


@transaction.atomic
def vincular_dispositivo(*, serial, codigo, cliente):
    """Registra la tarjeta a nombre de un cliente (un solo uso)."""
    encontrado = verificar_credencial(serial, codigo)
    if encontrado is None:
        raise ErrorDispositivos(MENSAJE_TARJETA_INVALIDA)
    dispositivo = Dispositivo.objects.select_for_update().get(pk=encontrado.pk)
    if dispositivo.bloqueado or dispositivo.cliente_id:
        raise ErrorDispositivos(MENSAJE_TARJETA_INVALIDA)
    configuracion = plataforma.configuracion()
    maximo = configuracion.max_vehiculos_por_cliente if configuracion else 3
    if Dispositivo.objects.filter(cliente=cliente).count() >= maximo:
        raise ErrorDispositivos(f"Ya tiene el máximo de {maximo} vehículos registrados.")
    dispositivo.cliente = cliente
    dispositivo.vinculado_en = timezone.now()
    dispositivo.save()
    _evento(dispositivo, TipoEvento.VINCULADO, actor=cliente.usuario, cliente=cliente)
    servicio_vehiculos.crear_para_dispositivo(dispositivo)
    return dispositivo


@transaction.atomic
def bloquear(dispositivo_id, actor, motivo):
    motivo = (motivo or "").strip()
    if not motivo:
        raise ErrorDispositivos("Indique el motivo del bloqueo.")
    if len(motivo) > 200:
        raise ErrorDispositivos("El motivo no puede superar 200 caracteres.")
    dispositivo = Dispositivo.objects.select_for_update().get(pk=dispositivo_id)
    if dispositivo.bloqueado:
        raise ErrorDispositivos("El dispositivo ya está bloqueado.")
    dispositivo.bloqueado = True
    dispositivo.bloqueado_motivo = motivo
    dispositivo.bloqueado_en = timezone.now()
    dispositivo.save()
    _evento(dispositivo, TipoEvento.BLOQUEADO, actor=actor, cliente=dispositivo.cliente, nota=motivo)
    avisos.intentar(avisos.avisar_bloqueo, dispositivo, motivo)
    return dispositivo


@transaction.atomic
def desbloquear(dispositivo_id, actor):
    dispositivo = Dispositivo.objects.select_for_update().get(pk=dispositivo_id)
    if not dispositivo.bloqueado:
        raise ErrorDispositivos("El dispositivo no está bloqueado.")
    dispositivo.bloqueado = False
    dispositivo.save()
    _evento(dispositivo, TipoEvento.DESBLOQUEADO, actor=actor, cliente=dispositivo.cliente)
    avisos.intentar(avisos.avisar_desbloqueo, dispositivo)
    return dispositivo


@transaction.atomic
def desvincular(dispositivo_id, actor, nota=""):
    """Suelta el dispositivo de su cliente. Solo un administrador."""
    if actor is None or not actor.tiene_algun_rol((GRUPO_ADMINISTRADOR,)):
        raise ErrorDispositivos("Solo un administrador puede desvincular un dispositivo.")
    dispositivo = Dispositivo.objects.select_for_update().select_related("cliente").get(pk=dispositivo_id)
    if not dispositivo.cliente_id:
        raise ErrorDispositivos("El dispositivo no está vinculado a ningún cliente.")
    anterior = dispositivo.cliente
    servicio_vehiculos.archivar_de_dispositivo(dispositivo)
    dispositivo.cliente = None
    dispositivo.vinculado_en = None
    dispositivo.save()
    _evento(dispositivo, TipoEvento.DESVINCULADO, actor=actor, cliente=anterior, nota=(nota or "").strip() or None)
    avisos.intentar(avisos.avisar_desvinculacion, anterior, dispositivo)
    return dispositivo
