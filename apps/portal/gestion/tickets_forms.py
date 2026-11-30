from django import forms

from apps.portal.utiles import aplicar_bootstrap
from apps.tickets.models import MENSAJE_MAXIMO, Categoria, EstadoTicket, Prioridad


class FiltroTicketsForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Buscar")
    estado = forms.ChoiceField(
        required=False,
        label="Estado",
        choices=[("activos", "Sin cerrar"), ("", "Todos")] + list(EstadoTicket.choices),
    )
    prioridad = forms.ChoiceField(required=False, label="Prioridad", choices=[("", "Todas")] + list(Prioridad.choices))
    categoria = forms.ChoiceField(required=False, label="Categoría", choices=[("", "Todas")] + list(Categoria.choices))
    asignacion = forms.ChoiceField(
        required=False,
        label="Responsable",
        choices=[("", "Cualquiera"), ("mios", "Mis tickets"), ("sin_asignar", "Sin responsable")],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class RespuestaPersonalForm(forms.Form):
    texto = forms.CharField(
        min_length=2,
        max_length=MENSAJE_MAXIMO,
        label="Mensaje",
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class EstadoForm(forms.Form):
    estado = forms.ChoiceField(choices=EstadoTicket.choices, label="Estado")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class PrioridadForm(forms.Form):
    prioridad = forms.ChoiceField(choices=Prioridad.choices, label="Prioridad")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class AsignarForm(forms.Form):
    """'' = sin responsable, 'yo' = quien envía, o el id de otra persona del equipo (solo administradores)."""

    asignado = forms.CharField(required=False, max_length=12)
