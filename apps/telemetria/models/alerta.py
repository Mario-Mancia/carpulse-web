from django.db import models

from apps.core.constraints import en_lista
from apps.core.models.base import ModeloValidado


class TipoAlerta(models.TextChoices):
    ECT = "ect", "Temperatura del motor"
    VOLT = "volt", "Voltaje de la batería"
    LTFT = "ltft", "Ajuste de combustible"
    MIL = "mil", "Luz MIL"
    DTC = "dtc", "Código de falla"
    FF = "ff", "Datos congelados"
    CAB = "cab", "Temperatura de la cabina"
    GAS = "gas", "Gas en la cabina"
    HW = "hw", "Sensor del dispositivo"
    FUEL = "fuel", "Nivel de combustible"


class Severidad(models.IntegerChoices):
    INFORMATIVA = 0, "Informativa"
    ADVERTENCIA = 1, "Advertencia"
    CRITICA = 2, "Crítica"


class Alerta(ModeloValidado):
    """Una alerta que generó el dispositivo. (dispositivo, id_evento) es único: reenviar no duplica."""

    dispositivo = models.ForeignKey(
        "dispositivos.Dispositivo",
        on_delete=models.PROTECT,
        db_column="id_dispositivo",
        related_name="alertas",
    )
    vehiculo = models.ForeignKey(
        "vehiculos.Vehiculo",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_vehiculo",
        related_name="alertas",
    )
    sincronizacion = models.ForeignKey(
        "telemetria.Sincronizacion",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_sincronizacion",
        related_name="alertas",
    )
    id_evento = models.CharField(max_length=15)
    tipo = models.CharField(max_length=4, choices=TipoAlerta.choices)
    severidad = models.PositiveSmallIntegerField(choices=Severidad.choices)
    codigo = models.CharField(max_length=8, null=True, blank=True)
    valor_1 = models.FloatField(null=True, blank=True)
    valor_2 = models.FloatField(null=True, blank=True)
    valor_3 = models.FloatField(null=True, blank=True)
    ocurrida_en = models.DateTimeField()
    hora_exacta = models.BooleanField(default=True)
    recibida_en = models.DateTimeField(auto_now_add=True)

    campos_texto_opcional = ("codigo",)

    class Meta:
        db_table = "alertas"
        verbose_name = "alerta"
        verbose_name_plural = "alertas"
        ordering = ["-ocurrida_en", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["dispositivo", "id_evento"], name="uq_alertas_dispositivo_evento"),
            en_lista("ck_alertas_tipo", "tipo", TipoAlerta.values),
            en_lista("ck_alertas_severidad", "severidad", Severidad.values),
        ]
        indexes = [
            models.Index(fields=["vehiculo", "-ocurrida_en"], name="idx_alertas_vehiculo_fecha"),
            models.Index(fields=["dispositivo", "-ocurrida_en"], name="idx_alertas_disp_fecha"),
            models.Index(fields=["ocurrida_en"], name="idx_alertas_fecha"),
        ]

    def __str__(self):
        return f"{self.tipo} {self.codigo or ''} sev={self.severidad}".strip()

    @property
    def valores(self):
        return (self.valor_1, self.valor_2, self.valor_3)
