from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.control.models.mantenimiento import COSTO_MAXIMO, KM_MAXIMO, validar_fecha_no_futura
from apps.core.constraints import restriccion
from apps.core.models.base import ModeloValidado

LITROS_MAXIMO = Decimal("2000")


class Recarga(ModeloValidado):
    """Una carga de combustible. Los litros y el kilometraje se guardan en L y km."""

    vehiculo = models.ForeignKey(
        "vehiculos.Vehiculo", on_delete=models.PROTECT, db_column="id_vehiculo", related_name="recargas"
    )
    fecha = models.DateField(validators=[validar_fecha_no_futura])
    kilometraje = models.PositiveIntegerField(validators=[MaxValueValidator(KM_MAXIMO)])
    litros = models.DecimalField(
        max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(LITROS_MAXIMO)]
    )
    costo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(COSTO_MAXIMO)],
    )
    tanque_lleno = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "recargas_combustible"
        verbose_name = "recarga de combustible"
        verbose_name_plural = "recargas de combustible"
        ordering = ["-fecha", "-kilometraje", "-id"]
        constraints = [
            restriccion("ck_recargas_litros", Q(litros__gt=0)),
            restriccion("ck_recargas_costo", Q(costo__isnull=True) | Q(costo__gte=0)),
        ]
        indexes = [
            models.Index(fields=["vehiculo", "kilometraje"], name="idx_rec_veh_km"),
            models.Index(fields=["vehiculo", "fecha"], name="idx_rec_veh_fecha"),
        ]

    def __str__(self):
        return f"Recarga del {self.fecha:%d/%m/%Y}"
