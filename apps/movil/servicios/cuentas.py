"""Registro, acceso con Google, confirmación de correo y recuperación de contraseña para la app."""
from allauth.account.forms import ResetPasswordForm
from allauth.account.models import EmailAddress
from allauth.account.signals import user_signed_up
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import Group
from django.db import transaction

from apps.clientes.services.clientes import asegurar_cliente
from apps.dispositivos.services.dispositivos import (
    MENSAJE_TARJETA_INVALIDA,
    ErrorDispositivos,
    vincular_dispositivo,
)
from apps.movil import errores, limites
from apps.movil.errores import ErrorApi
from apps.movil.forms import correo_en_uso, nombre_o_vacio
from apps.movil.servicios import google, sesion
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_PENDIENTE, GRUPO_CLIENTE
from apps.usuarios.models import Usuario

PROVEEDOR = "google"


def _sin_correo():
    return ErrorApi(
        503, "correo_no_disponible",
        "No pudimos enviar el correo en este momento. Inténtalo de nuevo en unos minutos.",
    )


def penalizar_tarjeta_si_corresponde(request, formulario):
    """Un intento con tarjeta incorrecta cuenta para el freno (como en la web: nadie debe adivinar códigos)."""
    if MENSAJE_TARJETA_INVALIDA in formulario.non_field_errors():
        limites.registrar_fallo_de_tarjeta(request)


def _vincular_tarjeta(request, usuario, datos):
    cliente = asegurar_cliente(usuario)
    try:
        vincular_dispositivo(serial=datos["serial"], codigo=datos["codigo"], cliente=cliente)
    except ErrorDispositivos as error:
        limites.registrar_fallo_de_tarjeta(request)
        raise ErrorApi(400, "tarjeta_invalida", str(error), campos={"codigo": [str(error)]})


def _alta(request, usuario):
    """Lo mismo que hace la web al terminar el registro: grupo Customer y ficha de cliente."""
    Group.objects.get_or_create(name=GRUPO_CLIENTE)
    user_signed_up.send(sender=Usuario, request=request, user=usuario)


def enviar_confirmacion(request, usuario):
    direccion = EmailAddress.objects.filter(user=usuario, email__iexact=usuario.correo).first()
    if direccion is None:
        direccion = EmailAddress.objects.create(user=usuario, email=usuario.correo, primary=True, verified=False)
    if direccion.verified:
        return False
    try:
        direccion.send_confirmation(request, signup=False)
    except Exception as causa:  # el servidor de correo puede fallar: no se debe dejar la cuenta a medias
        raise _sin_correo() from causa
    return True


@transaction.atomic
def registrar_con_correo(request, datos):
    """Cuenta nueva con correo y contraseña: queda pendiente hasta que confirme el correo (igual que en la web)."""
    usuario = Usuario.objects.create_user(
        correo=datos["correo"],
        password=datos["password"],
        nombres=datos["nombres"],
        apellidos=datos["apellidos"],
        telefono=datos.get("telefono") or None,
        estado_id=ESTADO_PENDIENTE,
    )
    EmailAddress.objects.create(user=usuario, email=usuario.correo, primary=True, verified=False)
    _alta(request, usuario)
    _vincular_tarjeta(request, usuario, datos)
    try:
        EmailAddress.objects.get(user=usuario, email=usuario.correo).send_confirmation(request, signup=True)
    except Exception as causa:
        raise _sin_correo() from causa
    return usuario


@transaction.atomic
def registrar_con_google(request, claims, datos):
    """Cuenta nueva con Google: el correo ya viene verificado por Google, así que queda activa."""
    perfil = google.perfil_de(claims)
    if correo_en_uso(perfil["correo"]) or SocialAccount.objects.filter(provider=PROVEEDOR, uid=claims["sub"]).exists():
        raise ErrorApi(409, "cuenta_existente", "Ya existe una cuenta con este correo. Inicia sesión con Google.")
    usuario = Usuario.objects.create_user(
        correo=perfil["correo"],
        password=None,
        nombres=datos["nombres"],
        apellidos=datos["apellidos"],
        telefono=datos.get("telefono") or None,
        estado_id=ESTADO_ACTIVO,
    )
    EmailAddress.objects.create(user=usuario, email=usuario.correo, primary=True, verified=True)
    SocialAccount.objects.create(
        user=usuario, provider=PROVEEDOR, uid=claims["sub"], extra_data=google.datos_a_guardar(claims)
    )
    _alta(request, usuario)
    _vincular_tarjeta(request, usuario, datos)
    return usuario


@transaction.atomic
def iniciar_con_google(request, claims):
    """El usuario de una cuenta de Google ya vinculada; si el correo ya existe, la vincula. Si no hay cuenta: 404."""
    cuenta = SocialAccount.objects.select_related("user").filter(provider=PROVEEDOR, uid=claims["sub"]).first()
    if cuenta is not None:
        return cuenta.user
    perfil = google.perfil_de(claims)
    usuario = Usuario.objects.filter(correo__iexact=perfil["correo"]).first()
    if usuario is None:
        raise ErrorApi(
            404, "registro_requerido",
            "Aún no tienes cuenta. Completa tu registro con la tarjeta de tu dispositivo.",
            datos={
                "perfil": {
                    "correo": perfil["correo"],
                    "nombres": nombre_o_vacio(perfil["nombres"]),
                    "apellidos": nombre_o_vacio(perfil["apellidos"]),
                }
            },
        )
    # Se vincula solo a una cuenta de cliente ya confirmada: nunca al equipo ni a una cuenta sin confirmar.
    sesion.validar_cuenta_de_cliente(usuario)
    SocialAccount.objects.create(
        user=usuario, provider=PROVEEDOR, uid=claims["sub"], extra_data=google.datos_a_guardar(claims)
    )
    direccion, _ = EmailAddress.objects.get_or_create(
        user=usuario, email=usuario.correo, defaults={"primary": True, "verified": True}
    )
    if not direccion.verified:
        direccion.set_verified()
    return usuario


def reenviar_confirmacion(request, correo):
    """Respuesta siempre igual (no revela si el correo existe). Solo reenvía a cuentas de cliente sin confirmar."""
    usuario = Usuario.objects.filter(correo__iexact=correo, estado_id=ESTADO_PENDIENTE).first()
    if usuario is not None and not usuario.is_staff:
        enviar_confirmacion(request, usuario)


def recuperar_password(request, correo):
    formulario = ResetPasswordForm(data={"email": correo})
    if not formulario.is_valid():
        raise errores.de_formulario(formulario)
    try:
        formulario.save(request)
    except Exception as causa:
        raise _sin_correo() from causa
