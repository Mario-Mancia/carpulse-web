"""Lo que la app puede pedir sin haber iniciado sesión: estado del servicio, datos de la plataforma y catálogos."""
from django.utils import timezone

from apps.control.models import TipoMantenimiento
from apps.control.models.recordatorio import CADA_DIAS_MAXIMO, CADA_KM_MAXIMO, CADA_KM_MINIMO
from apps.clientes.models.cliente import UnidadDistancia, UnidadVolumen
from apps.core.services import plataforma
from apps.movil.base import VistaPublica
from apps.movil.respuestas import fecha_hora, responder
from apps.movil.servicios import google
from apps.portal.customer.control_forms import TIPOS_RECORDATORIO
from apps.portal.customer.metricas import PERIODOS as PERIODOS_METRICAS
from apps.telemetria.models import Severidad, TipoAlerta
from apps.tickets.models import MENSAJE_MAXIMO, Categoria, EstadoTicket

VERSION_API = 1


def _opciones(opciones):
    return [{"valor": valor, "texto": str(texto)} for valor, texto in opciones]


class SaludView(VistaPublica):
    """Para comprobar que hay conexión con el servidor (no consulta la base de datos)."""

    def get(self, request):
        return responder({"ok": True, "version_api": VERSION_API, "hora": fecha_hora(timezone.now())})


class ConfigView(VistaPublica):
    def get(self, request):
        configuracion = plataforma.configuracion()
        return responder(
            {
                "version_api": VERSION_API,
                "plataforma": {
                    "nombre": configuracion.nombre_plataforma if configuracion else "CarPulse",
                    "correo_contacto": configuracion.correo_contacto if configuracion else None,
                    "telefono_contacto": configuracion.telefono_contacto if configuracion else None,
                    "sitio_web": configuracion.sitio_web if configuracion else None,
                },
                "max_vehiculos": configuracion.max_vehiculos_por_cliente if configuracion else 3,
                "google_habilitado": google.habilitado(),
                "catalogos": {
                    "unidades_distancia": _opciones(UnidadDistancia.choices),
                    "unidades_volumen": _opciones(UnidadVolumen.choices),
                    "tipos_mantenimiento": _opciones(TipoMantenimiento.choices),
                    "tipos_recordatorio": _opciones(TIPOS_RECORDATORIO),
                    "tipos_alerta": _opciones(TipoAlerta.choices),
                    "severidades": _opciones(Severidad.choices),
                    "categorias_ticket": _opciones(Categoria.choices),
                    "estados_ticket": _opciones(EstadoTicket.choices),
                    "periodos_metricas": [{"valor": dias, "texto": texto} for dias, texto in PERIODOS_METRICAS],
                },
                "limites": {
                    "mensaje_ticket_maximo": MENSAJE_MAXIMO,
                    "recordatorio_cada_km": {"minimo": CADA_KM_MINIMO, "maximo": CADA_KM_MAXIMO},
                    "recordatorio_cada_dias_maximo": CADA_DIAS_MAXIMO,
                },
            }
        )

