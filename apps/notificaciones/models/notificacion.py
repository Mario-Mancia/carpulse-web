from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from apps.core.constraints import en_lista
from apps.core.models.base import ModeloValidado

# Solo rutas internas ("/cliente/..."): nunca una dirección externa ni "//otro-sitio".
validar_enlace = RegexValidator(
    regex=r"^/(?!/)\S*$",
    message="El enlace debe ser una ruta interna de la plataforma.",
    code="enlace_invalido",
)


class Nivel(models.TextChoices):
    INFO = "info", "Información"
    AVISO = "aviso", "Aviso"
    CRITICO = "critico", "Crítico"


class TipoNotificacion(models.TextChoices):
    ALERTA = "alerta", "Alerta del vehículo"
    RECORDATORIO = "recordatorio", "Recordatorio de mantenimiento"
    DISPOSITIVO = "dispositivo", "Dispositivo"
    SISTEMA = "sistema", "Plataforma"
    TICKET = "ticket", "Soporte"


ICONOS = {
    TipoNotificacion.ALERTA: "warning",
    TipoNotificacion.RECORDATORIO: "build",
    TipoNotificacion.DISPOSITIVO: "memory",
    TipoNotificacion.SISTEMA: "campaign",
    TipoNotificacion.TICKET: "support_agent",
}


class Notificacion(ModeloValidado):
    """Un aviso para una persona. (usuario, clave) es único: generar el mismo aviso dos veces no lo duplica."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_column="id_usuario",
        related_name="notificaciones",
    )
    vehiculo = models.ForeignKey(
        "vehiculos.Vehiculo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_vehiculo",
        related_name="notificaciones",
    )
    tipo = models.CharField(max_length=12, choices=TipoNotificacion.choices)
    nivel = models.CharField(max_length=8, choices=Nivel.choices, default=Nivel.INFO)
    titulo = models.CharField(max_length=120)
    mensaje = models.CharField(max_length=300, blank=True, default="")
    enlace = models.CharField(max_length=200, blank=True, default="", validators=[validar_enlace])
    clave = models.CharField(max_length=80)
    creada_en = models.DateTimeField(auto_now_add=True)
    leida_en = models.DateTimeField(null=True, blank=True)
    correo_pendiente = models.BooleanField(default=False)
    correo_intentos = models.PositiveSmallIntegerField(default=0)
    correo_enviado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notificaciones"
        verbose_name = "notificación"
        verbose_name_plural = "notificaciones"
        ordering = ["-creada_en", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["usuario", "clave"], name="uq_notificaciones_usuario_clave"),
            en_lista("ck_notificaciones_tipo", "tipo", TipoNotificacion.values),
            en_lista("ck_notificaciones_nivel", "nivel", Nivel.values),
        ]
        indexes = [
            models.Index(fields=["usuario", "leida_en", "-creada_en"], name="idx_notif_usuario_leida"),
            models.Index(fields=["creada_en"], name="idx_notif_creada"),
            models.Index(fields=["correo_pendiente"], condition=Q(correo_pendiente=True), name="idx_notif_correo_pend"),
        ]

    def __str__(self):
        return self.titulo

    @property
    def leida(self):
        return self.leida_en is not None

    @property
    def icono(self):
        return ICONOS.get(self.tipo, "notifications")
