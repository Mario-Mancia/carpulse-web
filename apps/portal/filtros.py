from django import forms

from apps.portal.utiles import aplicar_bootstrap
from apps.telemetria.models import Severidad, TipoAlerta


class FiltroAlertasForm(forms.Form):
    severidad = forms.ChoiceField(
        required=False,
        label="Severidad",
        choices=[("", "Todas")] + [(str(valor), etiqueta) for valor, etiqueta in Severidad.choices],
    )
    tipo = forms.ChoiceField(required=False, label="Tipo", choices=[("", "Todos")] + list(TipoAlerta.choices))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
