from django import forms

from apps.auditoria.acciones import ETIQUETAS
from apps.core.validators import validar_codigo, validar_nombre_persona, validar_telefono
from apps.portal.utiles import aplicar_bootstrap
from apps.usuarios.constants import ROLES_PERSONAL
from apps.usuarios.models import EstadoUsuario
from apps.usuarios.selectors.personal import etiqueta_rol

ROLES_OPCIONES = [(rol, etiqueta_rol(rol)) for rol in ROLES_PERSONAL]


def _opciones_estado():
    return [("", "Todos")] + [(str(e.pk), e.nombre) for e in EstadoUsuario.objects.order_by("pk")]


class _DatosEmpleado(forms.Form):
    nombres = forms.CharField(max_length=100, validators=[validar_nombre_persona], label="Nombres")
    apellidos = forms.CharField(max_length=100, validators=[validar_nombre_persona], label="Apellidos")
    telefono = forms.CharField(max_length=25, required=False, validators=[validar_telefono], label="Teléfono")
    rol = forms.ChoiceField(choices=ROLES_OPCIONES, label="Rol")
    codigo_empleado = forms.CharField(max_length=30, validators=[validar_codigo], label="Código de empleado")
    cargo = forms.CharField(max_length=100, label="Cargo")
    fecha_contratacion = forms.DateField(
        required=False, label="Fecha de contratación", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class EmpleadoNuevoForm(_DatosEmpleado):
    correo = forms.EmailField(max_length=150, label="Correo")
    clave = forms.CharField(
        required=False,
        strip=False,
        label="Contraseña inicial (opcional)",
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
        help_text="Si la deja vacía se genera una segura y se muestra una sola vez.",
    )
    field_order = ["correo", "nombres", "apellidos", "telefono", "rol", "codigo_empleado", "cargo", "fecha_contratacion", "clave"]

    def clean_correo(self):
        return self.cleaned_data["correo"].strip().lower()


class EmpleadoEditarForm(_DatosEmpleado):
    estado = forms.ModelChoiceField(queryset=EstadoUsuario.objects.none(), label="Estado de la cuenta")
    empleado_activo = forms.BooleanField(required=False, label="Perfil de empleado activo")
    field_order = ["nombres", "apellidos", "telefono", "estado", "rol", "codigo_empleado", "cargo", "fecha_contratacion", "empleado_activo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estado"].queryset = EstadoUsuario.objects.order_by("pk")


class FiltroEmpleadosForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Buscar")
    rol = forms.ChoiceField(required=False, label="Rol", choices=[("", "Todos")] + ROLES_OPCIONES)
    estado = forms.ChoiceField(required=False, label="Estado", choices=[("", "Todos")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estado"].choices = _opciones_estado()
        aplicar_bootstrap(self)


class FiltroClientesForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Buscar")
    estado = forms.ChoiceField(required=False, label="Estado", choices=[("", "Todos")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estado"].choices = _opciones_estado()
        aplicar_bootstrap(self)


class FiltroAuditoriaForm(forms.Form):
    q = forms.CharField(required=False, max_length=80, label="Buscar")
    accion = forms.ChoiceField(
        required=False, label="Acción", choices=[("", "Todas")] + [(k, v) for k, v in ETIQUETAS.items()]
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)


class MotivoSuspensionForm(forms.Form):
    motivo = forms.CharField(
        max_length=200,
        label="Motivo",
        widget=forms.TextInput(attrs={"placeholder": "Motivo de la suspensión"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
