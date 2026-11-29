from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.constraints import restriccion
from apps.core.models.base import ModeloValidado
from apps.core.validators import validar_codigo


class EstadoDispositivo(models.TextChoices):
    DISPONIBLE = "DISPONIBLE", "Disponible"
    VINCULADO = "VINCULADO", "Vinculado"
    BLOQUEADO = "BLOQUEADO", "Bloqueado"


class Dispositivo(ModeloValidado):
    """Una tarjeta = un dispositivo físico: serial + código.

    El código en claro NUNCA se guarda: solo su huella (HMAC). El estado se deduce:
    bloqueado -> Bloqueado; con cliente -> Vinculado; si no -> Disponible.
    """

    serial = models.CharField(max_length=40, unique=True, validators=[validar_codigo])
    codigo_hash = models.CharField(max_length=64)
    lote = models.ForeignKey(
        "dispositivos.LoteTarjetas",
        on_delete=models.PROTECT,
        db_column="id_lote",
        related_name="dispositivos",
    )
    cliente = models.ForeignKey(
        "clientes.Cliente",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_cliente",
        related_name="dispositivos",
    )
    vinculado_en = models.DateTimeField(null=True, blank=True)
    bloqueado = models.BooleanField(default=False)
    bloqueado_motivo = models.CharField(max_length=200, null=True, blank=True)
    bloqueado_en = models.DateTimeField(null=True, blank=True)
    ultima_sincronizacion = models.DateTimeField(null=True, blank=True)
    firmware_version = models.CharField(max_length=30, null=True, blank=True)
    protocolo = models.PositiveSmallIntegerField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    campos_texto_opcional = ("bloqueado_motivo", "firmware_version")

    class Meta:
        db_table = "dispositivos"
        verbose_name = "dispositivo"
        verbose_name_plural = "dispositivos"
        ordering = ["-creado_en", "-id"]
        constraints = [
            restriccion(
                "ck_dispositivos_vinculo",
                Q(cliente__isnull=True, vinculado_en__isnull=True)
                | Q(cliente__isnull=False, vinculado_en__isnull=False),
            )
        ]

    def __str__(self):
        return self.serial

    @property
    def estado(self):
        if self.bloqueado:
            return EstadoDispositivo.BLOQUEADO
        if self.cliente_id:
            return EstadoDispositivo.VINCULADO
        return EstadoDispositivo.DISPONIBLE

    @property
    def estado_etiqueta(self):
        return EstadoDispositivo(self.estado).label

    def clean(self):
        super().clean()
        if self.serial:
            self.serial = self.serial.strip().upper()
        if bool(self.cliente_id) != bool(self.vinculado_en):
            raise ValidationError({"vinculado_en": "El cliente y la fecha de vinculación van siempre juntos."})
        if not self.bloqueado:
            self.bloqueado_motivo = None
            self.bloqueado_en = None
