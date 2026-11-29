from django import forms

from apps.clientes.models import Cliente
from apps.portal.utiles import aplicar_bootstrap
from apps.vehiculos.models import Vehiculo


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


class VehiculoForm(forms.ModelForm):
    class Meta:
        model = Vehiculo
        fields = ("alias", "marca", "modelo", "anio", "placa")
        labels = {
            "alias": "Nombre del vehículo",
            "marca": "Marca",
            "modelo": "Modelo",
            "anio": "Año",
            "placa": "Placa",
        }
        help_texts = {"alias": "Por ejemplo: Mi Corolla, Camioneta de trabajo."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
