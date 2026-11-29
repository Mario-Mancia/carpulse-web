from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.constraints import en_lista, restriccion
from apps.core.models.base import ModeloValidado

KM_MAXIMO = 2_000_000
COSTO_MAXIMO = Decimal("99999999.99")


class TipoMantenimiento(models.TextChoices):
    ACEITE = "aceite", "Cambio de aceite y filtro"
    FILTRO_AIRE = "filtro_aire", "Filtro de aire"
    FILTRO_COMBUSTIBLE = "filtro_combustible", "Filtro de combustible"
    BUJIAS = "bujias", "Bujías"
    FRENOS = "frenos", "Frenos"
    LLANTAS = "llantas", "Llantas (rotación o cambio)"
    ALINEACION = "alineacion", "Alineación y balanceo"
    BATERIA = "bateria", "Batería"
    REFRIGERANTE = "refrigerante", "Refrigerante"
    TRANSMISION = "transmision", "Aceite de transmisión"
    CORREA = "correa", "Correa de distribución o accesorios"
    REVISION = "revision", "Revisión general"
    OTRO = "otro", "Otro"


def validar_fecha_no_futura(valor):
    # Un día de tolerancia por las zonas horarias.
    if valor and valor > timezone.localdate() + timedelta(days=1):
        raise ValidationError("La fecha no puede ser futura.", code="fecha_futura")


class Mantenimiento(ModeloValidado):
    """Un servicio hecho al vehículo (cambio de aceite, frenos...). El kilometraje se guarda en km."""

    vehiculo = models.ForeignKey(
        "vehiculos.Vehiculo", on_delete=models.PROTECT, db_column="id_vehiculo", related_name="mantenimientos"
    )
    tipo = models.CharField(max_length=20, choices=TipoMantenimiento.choices)
    fecha = models.DateField(validators=[validar_fecha_no_futura])
    kilometraje = models.PositiveIntegerField(validators=[MaxValueValidator(KM_MAXIMO)])
    costo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(COSTO_MAXIMO)],
    )
    taller = models.CharField(max_length=100, null=True, blank=True)
    notas = models.CharField(max_length=300, null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    campos_texto_opcional = ("taller", "notas")

    class Meta:
        db_table = "mantenimientos"
        verbose_name = "mantenimiento"
        verbose_name_plural = "mantenimientos"
        ordering = ["-fecha", "-kilometraje", "-id"]
        constraints = [
            en_lista("ck_mantenimientos_tipo", "tipo", TipoMantenimiento.values),
            restriccion("ck_mantenimientos_costo", Q(costo__isnull=True) | Q(costo__gte=0)),
        ]
        indexes = [
            models.Index(fields=["vehiculo", "tipo", "fecha"], name="idx_mant_veh_tipo_fecha"),
            models.Index(fields=["vehiculo", "fecha"], name="idx_mant_veh_fecha"),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.fecha:%d/%m/%Y}"
