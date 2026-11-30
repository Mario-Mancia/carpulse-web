from django import forms

from apps.portal.utiles import aplicar_bootstrap

ASUNTOS = [
    ("consulta", "Consulta general"),
    ("soporte", "Soporte técnico"),
    ("tarjeta", "Quiero adquirir una tarjeta"),
    ("sugerencia", "Sugerencia"),
    ("otro", "Otro"),
]


class ContactoForm(forms.Form):
    nombre = forms.CharField(max_length=100, label="Nombre")
    correo = forms.EmailField(max_length=150, label="Correo para responderte")
    asunto = forms.ChoiceField(choices=ASUNTOS, label="Asunto")
    mensaje = forms.CharField(
        min_length=10,
        max_length=2000,
        label="Mensaje",
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    # Campo trampa: las personas no lo ven; los robots suelen rellenarlo.
    otro_contacto = forms.CharField(
        required=False,
        max_length=100,
        label="No rellenar este campo",
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)

    @property
    def etiqueta_asunto(self):
        return dict(ASUNTOS).get(self.cleaned_data.get("asunto"), "")
