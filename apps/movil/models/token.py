from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models.base import ModeloValidado


class TokenMovil(ModeloValidado):
    """Una sesión de la app móvil. Solo se guarda la huella (SHA-256) del token: el token en claro viaja una vez."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_column="id_usuario",
        related_name="tokens_movil",
    )
    huella = models.CharField(max_length=64, unique=True)
    dispositivo = models.CharField(max_length=80, blank=True, default="")
    ip = models.GenericIPAddressField(null=True, blank=True)
    creado_en = models.DateTimeField(default=timezone.now)
    expira_en = models.DateTimeField()
    ultimo_uso_en = models.DateTimeField(null=True, blank=True)
    revocado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tokens_movil"
        verbose_name = "sesión móvil"
        verbose_name_plural = "sesiones móviles"
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["usuario", "revocado_en"], name="idx_tokens_usuario"),
            models.Index(fields=["expira_en"], name="idx_tokens_expira"),
        ]

    def __str__(self):
        return f"{self.usuario_id} · {self.dispositivo or 'móvil'}"

    @property
    def vigente(self):
        return self.revocado_en is None and self.expira_en > timezone.now()
