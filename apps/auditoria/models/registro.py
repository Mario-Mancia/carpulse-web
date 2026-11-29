from django.conf import settings
from django.db import models

from apps.core.models.base import ModeloValidado


class Registro(ModeloValidado):
    """Quién hizo qué. Se escribe y se lee; no se edita ni se borra desde la plataforma.

    Guarda una copia del correo del actor y un texto del objeto, para que el registro siga
    siendo legible aunque la cuenta cambie o desaparezca.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_actor",
        related_name="+",
    )
    actor_correo = models.CharField(max_length=150)
    accion = models.CharField(max_length=40)
    objeto_tipo = models.CharField(max_length=40)
    objeto_id = models.CharField(max_length=40, blank=True, default="")
    objeto_texto = models.CharField(max_length=200, blank=True, default="")
    detalle = models.CharField(max_length=300, null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    campos_texto_opcional = ("detalle",)

    class Meta:
        db_table = "auditoria_registros"
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["accion", "-creado_en"], name="idx_audit_accion_fecha"),
            models.Index(fields=["objeto_tipo", "objeto_id"], name="idx_audit_objeto"),
        ]

    def __str__(self):
        return f"{self.accion} por {self.actor_correo}"
