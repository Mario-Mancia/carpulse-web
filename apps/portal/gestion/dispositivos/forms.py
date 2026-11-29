from django import forms

from apps.dispositivos.models import EstadoDispositivo, LoteTarjetas
from apps.dispositivos.models.lote import MAX_TARJETAS_POR_LOTE


class FiltroDispositivosForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Buscar")
    estado = forms.ChoiceField(
        required=False,
        label="Estado",
        choices=[("", "Todos")] + list(EstadoDispositivo.choices),
    )
    lote = forms.ModelChoiceField(queryset=LoteTarjetas.objects.none(), required=False, empty_label="Todos", label="Lote")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lote"].queryset = LoteTarjetas.objects.all()
        for campo in self.fields.values():
            clase = "form-select" if isinstance(campo.widget, forms.Select) else "form-control"
            campo.widget.attrs["class"] = clase


class LoteForm(forms.Form):
    nombre = forms.CharField(max_length=80, label="Nombre del lote", help_text="Ejemplo: Lote 2026-11-A")
    cantidad = forms.IntegerField(min_value=1, max_value=MAX_TARJETAS_POR_LOTE, initial=10, label="Cantidad de tarjetas")
    serial_manual = forms.CharField(
        required=False,
        max_length=40,
        label="Serial manual (opcional)",
        help_text="Solo con cantidad 1. Útil para registrar una placa que ya tiene su serial grabado.",
    )
    notas = forms.CharField(required=False, max_length=250, label="Notas")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "form-control"


class MotivoBloqueoForm(forms.Form):
    motivo = forms.CharField(max_length=200, label="Motivo del bloqueo")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["motivo"].widget.attrs["class"] = "form-control"


class DesvincularForm(forms.Form):
    confirmar = forms.BooleanField(required=True, label="Confirmo que quiero desvincular este dispositivo")
    nota = forms.CharField(required=False, max_length=250, label="Nota (opcional)")
