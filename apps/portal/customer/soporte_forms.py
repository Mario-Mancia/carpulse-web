from django import forms

from apps.portal.utiles import aplicar_bootstrap
from apps.tickets.models import MENSAJE_MAXIMO, Categoria
from apps.vehiculos.selectors.vehiculos import vehiculos_de


class TicketNuevoForm(forms.Form):
    categoria = forms.ChoiceField(choices=Categoria.choices, label="¿Sobre qué es?")
    vehiculo = forms.ModelChoiceField(
        queryset=None, required=False, empty_label="No aplica a un vehículo", label="Vehículo (opcional)"
    )
    asunto = forms.CharField(min_length=5, max_length=120, label="Asunto")
    mensaje = forms.CharField(
        min_length=10,
        max_length=MENSAJE_MAXIMO,
        label="Cuéntanos qué pasa",
        widget=forms.Textarea(attrs={"rows": 6}),
        help_text="Mientras más detalle, más rápido podemos ayudarte.",
    )

    def __init__(self, *args, cliente, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vehiculo"].queryset = vehiculos_de(cliente)
        aplicar_bootstrap(self)


class RespuestaForm(forms.Form):
    texto = forms.CharField(
        min_length=2,
        max_length=MENSAJE_MAXIMO,
        label="Tu respuesta",
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class CalificarForm(forms.Form):
    puntos = forms.ChoiceField(choices=[(str(n), str(n)) for n in range(1, 6)], label="Calificación")
    comentario = forms.CharField(
        required=False,
        max_length=300,
        label="Comentario (opcional)",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
        self.fields["puntos"].widget.attrs.pop("class", None)
