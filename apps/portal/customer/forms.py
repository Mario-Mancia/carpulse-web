from django import forms

from apps.clientes.models import Cliente
from apps.portal.utiles import aplicar_bootstrap


class TarjetaForm(forms.Form):
    serial = forms.CharField(max_length=40, label="Serial de la tarjeta")
    codigo = forms.CharField(max_length=20, label="Código de la tarjeta")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class AjustesForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ("nombres", "apellidos", "telefono", "unidad_distancia", "unidad_volumen", "notificar_correo")
        labels = {
            "nombres": "Nombres",
            "apellidos": "Apellidos",
            "telefono": "Teléfono",
            "unidad_distancia": "Unidad de distancia",
            "unidad_volumen": "Unidad de volumen",
            "notificar_correo": "Recibir avisos por correo",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
