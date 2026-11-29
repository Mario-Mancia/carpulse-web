from django import forms


def aplicar_bootstrap(formulario):
    """Agrega las clases de Bootstrap a los campos de un formulario."""
    for campo in formulario.fields.values():
        widget = campo.widget
        if isinstance(widget, forms.CheckboxInput):
            clase = "form-check-input"
        elif isinstance(widget, forms.Select):
            clase = "form-select"
        else:
            clase = "form-control"
        widget.attrs["class"] = f"{widget.attrs.get('class', '')} {clase}".strip()
    return formulario
