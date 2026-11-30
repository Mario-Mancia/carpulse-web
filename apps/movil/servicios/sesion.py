"""Quién puede entrar a la app y cómo se abre una sesión móvil (con correo o con Google)."""
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from apps.clientes.services.clientes import asegurar_cliente
from apps.movil import limites
from apps.movil.errores import ErrorApi
from apps.movil.serializadores import sesion_de
from apps.movil.servicios import tokens
from apps.usuarios.constants import (
    ESTADO_ACTIVO,
    ESTADO_PENDIENTE,
    GRUPO_CLIENTE,
    GRUPOS,
    ROLES_PERSONAL,
)
from apps.usuarios.models import Usuario

MENSAJE_CREDENCIALES = "El correo o la contraseña no son correctos."
MENSAJE_SOLO_CLIENTES = "Esta aplicación es solo para clientes de CarPulse. Usa el portal web para gestionar la plataforma."
_hash_falso = None


def validar_cuenta_de_cliente(usuario):
    """Solo una cuenta de Cliente, activa, puede usar la app. Lanza ErrorApi (403) si no."""
    if usuario.is_staff or usuario.is_superuser:
        raise ErrorApi(403, "rol_no_permitido", MENSAJE_SOLO_CLIENTES)
    grupos = set(usuario.groups.filter(name__in=GRUPOS).values_list("name", flat=True))
    if grupos & set(ROLES_PERSONAL) or GRUPO_CLIENTE not in grupos:
        raise ErrorApi(403, "rol_no_permitido", MENSAJE_SOLO_CLIENTES)
    if usuario.estado_id == ESTADO_PENDIENTE:
        raise ErrorApi(
            403, "correo_no_confirmado",
            "Confirma tu correo para entrar. Te enviamos un mensaje con el enlace.",
        )
    if not usuario.is_active or usuario.estado_id != ESTADO_ACTIVO:
        raise ErrorApi(403, "cuenta_no_habilitada", "Tu cuenta no está habilitada. Escríbenos si crees que es un error.")


def _contrasena_correcta(usuario, password):
    """Comprueba la contraseña. Si la cuenta no existe hace el mismo trabajo para no delatarlo por el tiempo."""
    global _hash_falso
    if usuario is None or not usuario.has_usable_password():
        if _hash_falso is None:
            _hash_falso = make_password("carpulse-sin-cuenta")
        check_password(password, _hash_falso)
        return False
    return usuario.check_password(password)


def autenticar_con_correo(request, correo, password):
    """Comprueba correo y contraseña con el mismo freno que el acceso web. Devuelve el usuario o lanza ErrorApi."""
    correo = (correo or "").strip().lower()
    ip = limites.ip_de(request)
    limites.consumir("login_ip", ip, 120, 600)
    maximo, ventana = limites.bloqueo_de_acceso()
    identificador = f"{ip}|{correo}"
    if limites.bloqueado("login", identificador, maximo):
        raise ErrorApi(
            429, "demasiados_intentos",
            "Demasiados intentos fallidos. Inténtalo de nuevo más tarde.",
            cabeceras={"Retry-After": str(ventana)},
        )
    usuario = Usuario.objects.filter(correo__iexact=correo).first() if correo else None
    if not _contrasena_correcta(usuario, password or ""):
        limites.fallo("login", identificador, ventana)
        raise ErrorApi(401, "credenciales_invalidas", MENSAJE_CREDENCIALES)
    limites.limpiar("login", identificador)
    return usuario


def abrir(request, usuario, dispositivo=""):
    """Inicia la sesión móvil de una cuenta ya verificada. Devuelve el SesionDto (diccionario)."""
    validar_cuenta_de_cliente(usuario)
    cliente = asegurar_cliente(usuario)
    ahora = timezone.now()
    if getattr(settings, "SESION_UNICA", True):
        tokens.revocar_otros(usuario, ahora=ahora)
    token, registro = tokens.emitir(usuario, dispositivo=dispositivo, ip=limites.ip_de(request), ahora=ahora)
    Usuario.objects.filter(pk=usuario.pk).update(last_login=ahora)
    return sesion_de(token, registro, usuario, cliente)
