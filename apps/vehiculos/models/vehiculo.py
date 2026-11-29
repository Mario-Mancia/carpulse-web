import re

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

from apps.core.constraints import restriccion
from apps.core.models.base import ModeloValidado

validar_placa = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9 \-]{1,13}[A-Za-z0-9]$",
    message="La placa admite letras, números, espacios y guiones (3 a 15 caracteres).",
    code="placa_invalida",
)
validar_vin = RegexValidator(
    regex=r"^[A-HJ-NPR-Z0-9]{17}$",
    message="El VIN debe tener 17 caracteres (sin I, O ni Q).",
    code="vin_invalido",
    flags=re.IGNORECASE,
)

ANIO_MINIMO = 1980
ANIO_MAXIMO = 2035
ODOMETRO_MAXIMO = 2_000_000


class Vehiculo(ModeloValidado):
    """Un vehículo por dispositivo. Se crea solo al vincular la tarjeta.

    Si el dispositivo se desvincula, el vehículo queda archivado (activo=False, sin dispositivo)
    para conservar su historial; el nuevo dueño recibe un vehículo nuevo.
    """

    cliente = models.ForeignKey(
        "clientes.Cliente",
        on_delete=models.PROTECT,
        db_column="id_cliente",
        related_name="vehiculos",
    )
    dispositivo = models.OneToOneField(
        "dispositivos.Dispositivo",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_dispositivo",
        related_name="vehiculo",
    )
    alias = models.CharField(max_length=60, default="Mi vehículo")
    marca = models.CharField(max_length=50, null=True, blank=True)
    modelo = models.CharField(max_length=50, null=True, blank=True)
    anio = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(ANIO_MINIMO), MaxValueValidator(ANIO_MAXIMO)]
    )
    placa = models.CharField(max_length=15, null=True, blank=True, validators=[validar_placa])
    vin = models.CharField(max_length=17, null=True, blank=True, validators=[validar_vin])
    protocolo_obd = models.CharField(max_length=14, null=True, blank=True)
    monitores = models.CharField(max_length=8, blank=True, default="")
    monitores_en = models.DateTimeField(null=True, blank=True)
    # Kilometraje que reportó el dispositivo (solo si el vehículo lo expone) y cuándo llegó.
    odometro_km = models.PositiveIntegerField(null=True, blank=True, validators=[MaxValueValidator(ODOMETRO_MAXIMO)])
    odometro_en = models.DateTimeField(null=True, blank=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    campos_texto_opcional = ("marca", "modelo", "placa", "vin", "protocolo_obd")

    class Meta:
        db_table = "vehiculos"
        verbose_name = "vehículo"
        verbose_name_plural = "vehículos"
        ordering = ["creado_en", "id"]
        constraints = [
            restriccion("ck_vehiculos_activo_dispositivo", Q(activo=False) | Q(dispositivo__isnull=False)),
        ]
        indexes = [models.Index(fields=["cliente", "activo"], name="idx_vehiculos_cliente_activo")]

    def __str__(self):
        return self.alias

    @property
    def descripcion(self):
        partes = [p for p in (self.marca, self.modelo, str(self.anio) if self.anio else None) if p]
        return " ".join(partes)

    def clean(self):
        super().clean()
        self.alias = (self.alias or "").strip()
        if not self.alias:
            raise ValidationError({"alias": "Escriba un nombre para el vehículo."})
        if self.placa:
            self.placa = self.placa.strip().upper()
        if self.vin:
            self.vin = self.vin.strip().upper()
