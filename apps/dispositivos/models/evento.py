from django.conf import settings
from django.db import models

from apps.core.constraints import en_lista
from apps.core.models.base import ModeloValidado


class TipoEvento(models.TextChoices):
    GENERADO = "GENERADO", "Tarjeta generada"
    VINCULADO = "VINCULADO", "Vinculado a un cliente"
    DESVINCULADO = "DESVINCULADO", "Desvinculado"
    BLOQUEADO = "BLOQUEADO", "Bloqueado"
    DESBLOQUEADO = "DESBLOQUEADO", "Desbloqueado"


class EventoDispositivo(ModeloValidado):
    dispositivo = models.ForeignKey(
        "dispositivos.Dispositivo",
        on_delete=models.CASCADE,
        db_column="id_dispositivo",
        related_name="eventos",
    )
    tipo = models.CharField(max_length=20, choices=TipoEvento.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_actor",
        related_name="eventos_dispositivo",
    )
    cliente = models.ForeignKey(
        "clientes.Cliente",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_cliente",
        related_name="+",
    )
    nota = models.CharField(max_length=250, null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    campos_texto_opcional = ("nota",)

    class Meta:
        db_table = "eventos_dispositivo"
        verbose_name = "evento de dispositivo"
        verbose_name_plural = "eventos de dispositivo"
        ordering = ["-creado_en", "-id"]
        constraints = [en_lista("ck_eventos_dispositivo_tipo", "tipo", TipoEvento.values)]
        indexes = [models.Index(fields=["dispositivo", "-creado_en"], name="idx_eventos_disp_fecha")]

    def __str__(self):
        return f"{self.dispositivo_id} {self.tipo}"
