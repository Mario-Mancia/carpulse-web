"""Formularios de registro: cuenta con correo y contraseña, o con Google.

En los dos casos hace falta una tarjeta válida (serial + código de un solo uso). La tarjeta se
vincula al cliente en la misma petición (ATOMIC_REQUESTS): si algo falla, no queda nada a medias.
"""
from allauth.account.forms import SignupForm
from allauth.socialaccount.forms import SignupForm as SocialSignupForm
from django import forms
from django.core.exceptions import ValidationError

from apps.clientes.services.clientes import asegurar_cliente
from apps.core.validators import validar_nombre_persona, validar_telefono
from apps.dispositivos.services.dispositivos import (
    MENSAJE_TARJETA_INVALIDA,
    verificar_credencial,
    vincular_dispositivo,
)
from apps.dispositivos.services.tarjetas import normalizar_serial


class CamposRegistro(forms.Form):
    nombres = forms.CharField(max_length=100, label="Nombres", validators=[validar_nombre_persona])
    apellidos = forms.CharField(max_length=100, label="Apellidos", validators=[validar_nombre_persona])
    telefono = forms.CharField(max_length=25, required=False, label="Teléfono (opcional)", validators=[validar_telefono])
    serial = forms.CharField(
        max_length=40,
        label="Serial de la tarjeta",
        help_text="Viene impreso en la tarjeta de tu dispositivo CarPulse.",
    )
    codigo = forms.CharField(
        max_length=20,
        label="Código de la tarjeta",
        help_text="Es de un solo uso: sirve para crear tu cuenta y vincular tu dispositivo.",
    )

    def clean_serial(self):
        return normalizar_serial(self.cleaned_data["serial"])

    def clean(self):
        datos = super().clean() or self.cleaned_data
        serial, codigo = datos.get("serial"), datos.get("codigo")
        if serial and codigo:
            dispositivo = verificar_credencial(serial, codigo)
            if dispositivo is None or dispositivo.bloqueado or dispositivo.cliente_id:
                raise ValidationError(MENSAJE_TARJETA_INVALIDA)
        return datos


def _vincular_tarjeta(usuario, datos):
    cliente = asegurar_cliente(usuario)
    vincular_dispositivo(serial=datos["serial"], codigo=datos["codigo"], cliente=cliente)


class RegistroForm(CamposRegistro, SignupForm):
    field_order = ["nombres", "apellidos", "email", "telefono", "password1", "password2", "serial", "codigo"]

    def save(self, request):
        usuario = super().save(request)
        _vincular_tarjeta(usuario, self.cleaned_data)
        return usuario


class RegistroSocialForm(CamposRegistro, SocialSignupForm):
    field_order = ["nombres", "apellidos", "email", "telefono", "serial", "codigo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cuenta = getattr(self.sociallogin, "account", None)
        extra = getattr(cuenta, "extra_data", None) or {}
        self.initial.setdefault("nombres", extra.get("given_name", ""))
        self.initial.setdefault("apellidos", extra.get("family_name", ""))

    def save(self, request):
        usuario = super().save(request)
        _vincular_tarjeta(usuario, self.cleaned_data)
        return usuario
