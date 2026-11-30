from django.conf import settings
from django.core.validators import MaxLengthValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.constraints import en_lista, restriccion
from apps.core.models.base import ModeloValidado


class Categoria(models.TextChoices):
    TECNICO = "tecnico", "Problema técnico"
    DISPOSITIVO = "dispositivo", "Mi dispositivo"
    CUENTA = "cuenta", "Mi cuenta"
    SUGERENCIA = "sugerencia", "Sugerencia"
    OTRO = "otro", "Otro"


class EstadoTicket(models.TextChoices):
    ABIERTO = "abierto", "Abierto"
    EN_PROCESO = "en_proceso", "En proceso"
    ESPERANDO = "esperando_cliente", "Esperando respuesta"
    RESUELTO = "resuelto", "Resuelto"
    CERRADO = "cerrado", "Cerrado"


# Los que cuentan para el límite por cliente y para "sin cerrar".
ESTADOS_ACTIVOS = (EstadoTicket.ABIERTO, EstadoTicket.EN_PROCESO, EstadoTicket.ESPERANDO)
ESTADOS_SIN_CERRAR = ESTADOS_ACTIVOS + (EstadoTicket.RESUELTO,)


class Prioridad(models.TextChoices):
    BAJA = "baja", "Baja"
    NORMAL = "normal", "Normal"
    ALTA = "alta", "Alta"


class TipoMensaje(models.TextChoices):
    CLIENTE = "cliente", "Cliente"
    PERSONAL = "personal", "Equipo"
    NOTA = "nota", "Nota interna"
    EVENTO = "evento", "Evento"


MENSAJE_MAXIMO = 2000


class Ticket(ModeloValidado):
    """Una conversación de soporte de un cliente con el equipo."""

    cliente = models.ForeignKey(
        "clientes.Cliente", on_delete=models.PROTECT, db_column="id_cliente", related_name="tickets"
    )
    vehiculo = models.ForeignKey(
        "vehiculos.Vehiculo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_vehiculo",
        related_name="tickets",
    )
    asignado_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_asignado",
        related_name="tickets_asignados",
    )
    categoria = models.CharField(max_length=12, choices=Categoria.choices, default=Categoria.TECNICO)
    asunto = models.CharField(max_length=120)
    estado = models.CharField(max_length=17, choices=EstadoTicket.choices, default=EstadoTicket.ABIERTO)
    prioridad = models.CharField(max_length=6, choices=Prioridad.choices, default=Prioridad.NORMAL)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    ultima_actividad_en = models.DateTimeField(default=timezone.now)
    resuelto_en = models.DateTimeField(null=True, blank=True)
    cerrado_en = models.DateTimeField(null=True, blank=True)
    calificacion = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comentario_calificacion = models.CharField(max_length=300, blank=True, default="")
    calificado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tickets"
        verbose_name = "ticket"
        verbose_name_plural = "tickets"
        ordering = ["-ultima_actividad_en", "-id"]
        constraints = [
            en_lista("ck_tickets_categoria", "categoria", Categoria.values),
            en_lista("ck_tickets_estado", "estado", EstadoTicket.values),
            en_lista("ck_tickets_prioridad", "prioridad", Prioridad.values),
            restriccion(
                "ck_tickets_calificacion", Q(calificacion__isnull=True) | Q(calificacion__gte=1, calificacion__lte=5)
            ),
        ]
        indexes = [
            models.Index(fields=["estado", "-ultima_actividad_en"], name="idx_tickets_estado_act"),
            models.Index(fields=["cliente", "-ultima_actividad_en"], name="idx_tickets_cliente_act"),
            models.Index(fields=["asignado_a", "estado"], name="idx_tickets_asignado"),
        ]

    def __str__(self):
        return f"{self.numero} {self.asunto}"

    @property
    def numero(self):
        return f"T-{self.pk:05d}" if self.pk else "T-nuevo"

    @property
    def esta_cerrado(self):
        return self.estado == EstadoTicket.CERRADO

    @property
    def se_puede_calificar(self):
        return self.estado in (EstadoTicket.RESUELTO, EstadoTicket.CERRADO) and self.calificacion is None


class MensajeTicket(ModeloValidado):
    """Un mensaje del cliente o del equipo, una nota interna o un evento (cambio de estado, asignación...)."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, db_column="id_ticket", related_name="mensajes")
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_autor",
        related_name="mensajes_ticket",
    )
    tipo = models.CharField(max_length=8, choices=TipoMensaje.choices)
    interno = models.BooleanField(default=False)
    texto = models.TextField(validators=[MaxLengthValidator(MENSAJE_MAXIMO)])
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tickets_mensajes"
        verbose_name = "mensaje de ticket"
        verbose_name_plural = "mensajes de tickets"
        ordering = ["creado_en", "id"]
        constraints = [
            en_lista("ck_tickets_mensajes_tipo", "tipo", TipoMensaje.values),
            restriccion("ck_tickets_mensajes_nota_interna", ~Q(tipo="nota") | Q(interno=True)),
        ]
        indexes = [models.Index(fields=["ticket", "creado_en"], name="idx_tickets_msj_ticket")]

    def __str__(self):
        return f"{self.get_tipo_display()} en {self.ticket_id}"
