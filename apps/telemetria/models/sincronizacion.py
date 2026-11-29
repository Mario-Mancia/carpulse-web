from django.db import models

from apps.core.models.base import ModeloValidado


class Sincronizacion(ModeloValidado):
    """Un envío del dispositivo (aunque venga vacío o repetido). Sirve para ver su actividad."""

    dispositivo = models.ForeignKey(
        "dispositivos.Dispositivo",
        on_delete=models.CASCADE,
        db_column="id_dispositivo",
        related_name="sincronizaciones",
    )
    recibida_en = models.DateTimeField(auto_now_add=True)
    arranque = models.PositiveBigIntegerField(null=True, blank=True)
    uptime_ms = models.PositiveBigIntegerField(null=True, blank=True)
    epoch_dispositivo = models.PositiveBigIntegerField(null=True, blank=True)
    eventos_recibidos = models.PositiveSmallIntegerField(default=0)
    eventos_nuevos = models.PositiveSmallIntegerField(default=0)
    eventos_duplicados = models.PositiveSmallIntegerField(default=0)
    eventos_descartados = models.PositiveSmallIntegerField(default=0)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "sincronizaciones"
        verbose_name = "sincronización"
        verbose_name_plural = "sincronizaciones"
        ordering = ["-recibida_en", "-id"]
        indexes = [
            models.Index(fields=["dispositivo", "-recibida_en"], name="idx_sinc_disp_fecha"),
            models.Index(fields=["recibida_en"], name="idx_sinc_fecha"),
        ]

    def __str__(self):
        return f"Sincronización {self.pk} del dispositivo {self.dispositivo_id}"
