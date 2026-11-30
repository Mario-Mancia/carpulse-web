"""Tokens de la app móvil: se emiten al iniciar sesión, se renuevan y se revocan al cerrar sesión.

El token es un secreto aleatorio ("cpm_..."); en la base solo queda su huella SHA-256.
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.movil.models import TokenMovil

PREFIJO = "cpm_"
LARGO_MAXIMO = 100
ACTUALIZAR_USO = timedelta(minutes=10)   # se anota el uso como máximo cada 10 minutos (menos escrituras)
RETENCION_DIAS = 30                       # los vencidos o revocados se conservan este tiempo antes de borrarse


def dias_de_vigencia():
    return getattr(settings, "API_MOVIL_DIAS_TOKEN", 30)


def huella_de(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def emitir(usuario, *, dispositivo="", ip=None, ahora=None):
    """Crea una sesión nueva. Devuelve (token en claro, registro)."""
    ahora = ahora or timezone.now()
    token = PREFIJO + secrets.token_urlsafe(32)
    registro = TokenMovil.objects.create(
        usuario=usuario,
        huella=huella_de(token),
        dispositivo=(dispositivo or "").strip()[:80],
        ip=ip,
        creado_en=ahora,
        expira_en=ahora + timedelta(days=dias_de_vigencia()),
    )
    return token, registro


def buscar(token, ahora=None):
    """El registro de un token vigente, o None (inexistente, revocado o vencido)."""
    if not token or not token.startswith(PREFIJO) or len(token) > LARGO_MAXIMO:
        return None
    ahora = ahora or timezone.now()
    registro = TokenMovil.objects.select_related("usuario").filter(huella=huella_de(token)).first()
    if registro is None or registro.revocado_en is not None or registro.expira_en <= ahora:
        return None
    return registro


def registrar_uso(registro, ip=None, ahora=None):
    ahora = ahora or timezone.now()
    if registro.ultimo_uso_en and ahora - registro.ultimo_uso_en < ACTUALIZAR_USO:
        return
    TokenMovil.objects.filter(pk=registro.pk).update(ultimo_uso_en=ahora, ip=ip or registro.ip)
    registro.ultimo_uso_en = ahora


def revocar(registro, ahora=None):
    TokenMovil.objects.filter(pk=registro.pk, revocado_en__isnull=True).update(revocado_en=ahora or timezone.now())


def revocar_otros(usuario, excepto_pk=None, ahora=None):
    """Cierra las demás sesiones móviles de la persona. Devuelve cuántas cerró."""
    consulta = TokenMovil.objects.filter(usuario=usuario, revocado_en__isnull=True)
    if excepto_pk is not None:
        consulta = consulta.exclude(pk=excepto_pk)
    return consulta.update(revocado_en=ahora or timezone.now())


def purgar(ahora=None):
    """Borra las sesiones vencidas o revocadas hace más de 30 días. Devuelve cuántas."""
    limite = (ahora or timezone.now()) - timedelta(days=RETENCION_DIAS)
    borradas = 0
    for filtro in ({"expira_en__lt": limite}, {"revocado_en__lt": limite}):
        cantidad, _ = TokenMovil.objects.filter(**filtro).delete()
        borradas += cantidad
    return borradas
