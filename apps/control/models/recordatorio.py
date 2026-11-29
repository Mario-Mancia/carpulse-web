from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.control.models.mantenimiento import TipoMantenimiento
from apps.core.constraints import en_lista, restriccion
from apps.core.models.base import ModeloValidado

CADA_KM_MINIMO = 100
CADA_KM_MAXIMO = 200_000
CADA_DIAS_MAXIMO = 3650


class Recordatorio(ModeloValidado):
    """Cada cuánto conviene repetir un servicio. Se calcula contra el último servicio de ese tipo."""

    vehiculo = models.ForeignKey(
        "vehiculos.Vehiculo", on_delete=models.PROTECT, db_column="id_vehiculo", related_name="recordatorios"
    )
    tipo = models.CharField(max_length=20, choices=TipoMantenimiento.choices)
    cada_km = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(CADA_KM_MINIMO), MaxValueValidator(CADA_KM_MAXIMO)]
    )
    cada_dias = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(CADA_DIAS_MAXIMO)]
    )
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recordatorios_mantenimiento"
        verbose_name = "recordatorio de mantenimiento"
        verbose_name_plural = "recordatorios de mantenimiento"
        ordering = ["tipo"]
        constraints = [
            models.UniqueConstraint(fields=["vehiculo", "tipo"], name="uq_recordatorio_vehiculo_tipo"),
            en_lista("ck_recordatorios_tipo", "tipo", TipoMantenimiento.values),
            restriccion("ck_recordatorios_intervalo", Q(cada_km__isnull=False) | Q(cada_dias__isnull=False)),
        ]

    def __str__(self):
        return self.get_tipo_display()

    def clean(self):
        super().clean()
        if self.cada_km is None and self.cada_dias is None:
            raise ValidationError("Indique cada cuántos kilómetros, cada cuántos días, o ambos.")
