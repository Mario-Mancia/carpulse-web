from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models.base import ModeloValidado

MAX_TARJETAS_POR_LOTE = 500


class LoteTarjetas(ModeloValidado):
    nombre = models.CharField(max_length=80, unique=True)
    cantidad = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(MAX_TARJETAS_POR_LOTE)]
    )
    notas = models.CharField(max_length=250, null=True, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_creado_por",
        related_name="lotes_creados",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    campos_texto_opcional = ("notas",)

    class Meta:
        db_table = "lotes_tarjetas"
        verbose_name = "lote de tarjetas"
        verbose_name_plural = "lotes de tarjetas"
        ordering = ["-creado_en", "-id"]

    def __str__(self):
        return self.nombre

    def clean(self):
        super().clean()
        if self.nombre:
            self.nombre = self.nombre.strip()
