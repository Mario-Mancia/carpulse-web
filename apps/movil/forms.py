"""Formularios de la API móvil. Para lo que ya existe en la web se reutilizan los mismos formularios (mismas reglas)."""
from allauth.account.models import EmailAddress
from django import forms
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError

from apps.core.validators import validar_nombre_persona
from apps.usuarios.forms.registro import CamposRegistro
from apps.usuarios.models import Usuario

MENSAJE_CORREO_EN_USO = "Ya existe una cuenta con este correo. Inicia sesión o recupera tu contraseña."


def correo_en_uso(correo):
    return (
        Usuario.objects.filter(correo__iexact=correo).exists()
        or EmailAddress.objects.filter(email__iexact=correo).exists()
    )


def nombre_o_vacio(valor):
    """El nombre de Google solo se usa si cumple las mismas reglas que el registro; si no, que lo escriba la persona."""
    valor = (valor or "").strip()
    try:
        validar_nombre_persona(valor)
    except ValidationError:
        return ""
    return valor


class LoginForm(forms.Form):
    correo = forms.CharField(max_length=150)
    password = forms.CharField(max_length=128, strip=False)
    dispositivo = forms.CharField(max_length=80, required=False)


class GoogleForm(forms.Form):
    id_token = forms.CharField(max_length=4096)
    nonce = forms.CharField(max_length=200)
    dispositivo = forms.CharField(max_length=80, required=False)


class RegistroCorreoForm(CamposRegistro):
    """Nombres, apellidos, teléfono y tarjeta (los mismos de la web) más correo y contraseña."""

    correo = forms.EmailField(max_length=150)
    password = forms.CharField(max_length=128, strip=False)

    def clean_correo(self):
        correo = self.cleaned_data["correo"].strip().lower()
        if correo_en_uso(correo):
            raise ValidationError(MENSAJE_CORREO_EN_USO)
        return correo

    def clean_password(self):
        password = self.cleaned_data["password"]
        persona = Usuario(
            correo=self.cleaned_data.get("correo", ""),
            nombres=self.cleaned_data.get("nombres", ""),
            apellidos=self.cleaned_data.get("apellidos", ""),
        )
        password_validation.validate_password(password, persona)
        return password


class RegistroGoogleForm(CamposRegistro):
    id_token = forms.CharField(max_length=4096)
    nonce = forms.CharField(max_length=200)


class CorreoForm(forms.Form):
    correo = forms.EmailField(max_length=150)


class CambiarPasswordForm(forms.Form):
    password_actual = forms.CharField(max_length=128, strip=False)
    password_nueva = forms.CharField(max_length=128, strip=False)
