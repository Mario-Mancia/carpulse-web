from django import forms
from django.core.exceptions import ValidationError

from apps.control.models import KM_MAXIMO, TipoMantenimiento
from apps.control.models.mantenimiento import COSTO_MAXIMO
from apps.control.models.recarga import LITROS_MAXIMO
from apps.control.models.recordatorio import CADA_DIAS_MAXIMO, CADA_KM_MAXIMO, CADA_KM_MINIMO
from apps.core.unidades import a_km, a_litros, de_km, de_litros, sigla_distancia, sigla_volumen
from apps.portal.utiles import aplicar_bootstrap

TIPOS_RECORDATORIO = [(v, e) for v, e in TipoMantenimiento.choices if v != TipoMantenimiento.OTRO]


def _fecha():
    return forms.DateField(label="Fecha", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))


def _costo():
    return forms.DecimalField(
        required=False, min_value=0, max_value=COSTO_MAXIMO, max_digits=10, decimal_places=2, label="Costo ($)"
    )


class _FormularioControl(forms.Form):
    """Base: los campos de distancia y volumen se escriben en las unidades del cliente y se guardan en km y L."""

    def __init__(self, *args, cliente, **kwargs):
        super().__init__(*args, **kwargs)
        self.unidad_distancia = cliente.unidad_distancia
        self.unidad_volumen = cliente.unidad_volumen
        for nombre in ("kilometraje", "cada_km"):
            if nombre in self.fields:
                base = self.fields[nombre].label
                self.fields[nombre].label = f"{base} ({sigla_distancia(self.unidad_distancia)})"
        if "litros" in self.fields:
            self.fields["litros"].label = f"Cantidad ({sigla_volumen(self.unidad_volumen)})"
        aplicar_bootstrap(self)

    def _km(self, nombre, minimo=0, maximo=KM_MAXIMO):
        valor = self.cleaned_data.get(nombre)
        if valor is None:
            return None
        km = a_km(valor, self.unidad_distancia)
        if km < minimo or km > maximo:
            raise ValidationError("El valor está fuera del rango permitido.")
        return km


class MantenimientoForm(_FormularioControl):
    tipo = forms.ChoiceField(choices=TipoMantenimiento.choices, label="Servicio realizado")
    fecha = _fecha()
    kilometraje = forms.IntegerField(min_value=0, label="Kilometraje")
    costo = _costo()
    taller = forms.CharField(required=False, max_length=100, label="Taller o lugar")
    notas = forms.CharField(
        required=False, max_length=300, label="Notas", widget=forms.Textarea(attrs={"rows": 3})
    )

    def clean_kilometraje(self):
        return self._km("kilometraje")

    @classmethod
    def inicial(cls, objeto, cliente):
        return {
            "tipo": objeto.tipo,
            "fecha": objeto.fecha,
            "kilometraje": de_km(objeto.kilometraje, cliente.unidad_distancia),
            "costo": objeto.costo,
            "taller": objeto.taller,
            "notas": objeto.notas,
        }


class RecargaForm(_FormularioControl):
    fecha = _fecha()
    kilometraje = forms.IntegerField(min_value=0, label="Kilometraje del tablero")
    litros = forms.DecimalField(min_value=0, max_digits=8, decimal_places=3, label="Cantidad")
    costo = _costo()
    tanque_lleno = forms.BooleanField(
        required=False,
        initial=True,
        label="Llené el tanque completo",
        help_text="Es lo que permite calcular el rendimiento entre dos llenados.",
    )

    def clean_kilometraje(self):
        return self._km("kilometraje")

    def clean_litros(self):
        litros = a_litros(self.cleaned_data["litros"], self.unidad_volumen)
        if litros <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        if litros > LITROS_MAXIMO:
            raise ValidationError("La cantidad es demasiado grande.")
        return litros

    @classmethod
    def inicial(cls, objeto, cliente):
        return {
            "fecha": objeto.fecha,
            "kilometraje": de_km(objeto.kilometraje, cliente.unidad_distancia),
            "litros": de_litros(objeto.litros, cliente.unidad_volumen),
            "costo": objeto.costo,
            "tanque_lleno": objeto.tanque_lleno,
        }


class RecordatorioForm(_FormularioControl):
    tipo = forms.ChoiceField(choices=TIPOS_RECORDATORIO, label="Servicio")
    cada_km = forms.IntegerField(required=False, min_value=1, label="Repetir cada")
    cada_dias = forms.IntegerField(
        required=False, min_value=1, max_value=CADA_DIAS_MAXIMO, label="o repetir cada (días)"
    )
    activo = forms.BooleanField(required=False, initial=True, label="Recordatorio activo")

    def clean_cada_km(self):
        try:
            return self._km("cada_km", minimo=CADA_KM_MINIMO, maximo=CADA_KM_MAXIMO)
        except ValidationError:
            raise ValidationError("Use un intervalo razonable (entre 100 y 200 000 km).")

    def clean(self):
        datos = super().clean()
        if not self._errors and datos.get("cada_km") is None and datos.get("cada_dias") is None:
            raise ValidationError("Indique cada cuántos kilómetros, cada cuántos días, o ambos.")
        return datos

    @classmethod
    def inicial(cls, objeto, cliente):
        return {
            "tipo": objeto.tipo,
            "cada_km": de_km(objeto.cada_km, cliente.unidad_distancia) if objeto.cada_km else None,
            "cada_dias": objeto.cada_dias,
            "activo": objeto.activo,
        }


class FiltroMantenimientosForm(forms.Form):
    tipo = forms.ChoiceField(required=False, label="Servicio", choices=[("", "Todos")] + TipoMantenimiento.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
