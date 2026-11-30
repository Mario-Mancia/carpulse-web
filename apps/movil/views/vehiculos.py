"""Vehículos del cliente: lista, detalle con resumen, edición, alertas, métricas y vinculación de dispositivos."""
from apps.core.series import periodo_valido
from apps.core.services import plataforma
from apps.dispositivos.models import Dispositivo
from apps.dispositivos.services.dispositivos import (
    MENSAJE_TARJETA_INVALIDA,
    ErrorDispositivos,
    vincular_dispositivo,
)
from apps.movil import errores, limites
from apps.movil.base import VistaApi
from apps.movil.errores import validar
from apps.movil.respuestas import pagina_de, responder
from apps.movil.serializadores import alerta_de, grafica_de, vehiculo_de
from apps.movil.utiles import con_valores_actuales
from apps.notificaciones.services import avisos
from apps.notificaciones.services.recordatorios import revisar_si_toca
from apps.portal.customer import metricas, resumen
from apps.portal.customer.forms import TarjetaForm, VehiculoForm
from apps.portal.filtros import FiltroAlertasForm
from apps.telemetria.presentacion import anotar
from apps.telemetria.selectors import alertas as selector_alertas
from apps.vehiculos.models import Vehiculo
from apps.vehiculos.selectors.vehiculos import vehiculo_de as buscar_vehiculo, vehiculos_de
from apps.vehiculos.services.vehiculos import asegurar_vehiculos

DIAS_CONTEO_LISTA = 7
DIAS_CONTEO_DETALLE = 30
SIN_ALERTAS = {"criticas": 0, "advertencias": 0}


def maximo_vehiculos():
    configuracion = plataforma.configuracion()
    return configuracion.max_vehiculos_por_cliente if configuracion else 3


class VistaVehiculo(VistaApi):
    """Base: carga el vehículo del cliente de la sesión (404 si es de otro o no existe)."""

    def cargar(self, request, pk):
        cliente = request.cliente
        asegurar_vehiculos(cliente)
        vehiculo = buscar_vehiculo(cliente, pk)
        if vehiculo is None:
            raise errores.no_encontrado("Vehículo no encontrado.")
        return cliente, vehiculo


class VehiculosView(VistaApi):
    def get(self, request):
        cliente = request.cliente
        asegurar_vehiculos(cliente)
        avisos.intentar(revisar_si_toca, cliente)
        vehiculos = list(vehiculos_de(cliente))
        conteos = selector_alertas.conteo_por_vehiculo([v.pk for v in vehiculos], dias=DIAS_CONTEO_LISTA)
        maximo = maximo_vehiculos()
        return responder(
            {
                "vehiculos": [vehiculo_de(v, cliente, conteos.get(v.pk, SIN_ALERTAS)) for v in vehiculos],
                "dias_conteo": DIAS_CONTEO_LISTA,
                "maximo": maximo,
                "puede_agregar": Dispositivo.objects.filter(cliente=cliente).count() < maximo,
            }
        )


class AgregarDispositivoView(VistaApi):
    """Vincula otra tarjeta (serial + código de un solo uso) a la cuenta: crea su vehículo."""

    def post(self, request):
        cliente = request.cliente
        limites.exigir_tarjeta_libre(request)
        datos = validar(TarjetaForm(self.cuerpo(request)))
        try:
            dispositivo = vincular_dispositivo(serial=datos["serial"], codigo=datos["codigo"], cliente=cliente)
        except ErrorDispositivos as error:
            if str(error) == MENSAJE_TARJETA_INVALIDA:
                limites.registrar_fallo_de_tarjeta(request)
                raise errores.ErrorApi(400, "tarjeta_invalida", str(error), campos={"codigo": [str(error)]})
            raise errores.regla(str(error))
        vehiculo = Vehiculo.objects.filter(dispositivo=dispositivo, activo=True).select_related("dispositivo").first()
        return responder({"vehiculo": vehiculo_de(vehiculo, cliente, detalle=True)}, 201)


class VehiculoDetalleView(VistaVehiculo):
    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        recientes = anotar(selector_alertas.alertas_de_vehiculo(vehiculo)[:10], cliente.unidad_distancia)
        datos = resumen.construir(cliente, vehiculo)
        datos["graficas"] = {nombre: grafica_de(g) for nombre, g in datos["graficas"].items()}
        return responder(
            {
                "vehiculo": vehiculo_de(
                    vehiculo, cliente, selector_alertas.conteo_de_vehiculo(vehiculo, dias=DIAS_CONTEO_DETALLE), detalle=True
                ),
                "dias_conteo": DIAS_CONTEO_DETALLE,
                "alertas_recientes": [alerta_de(a, True) for a in recientes],
                **datos,
            }
        )

    def put(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        formulario = VehiculoForm(con_valores_actuales(VehiculoForm, vehiculo, self.cuerpo(request)), instance=vehiculo)
        validar(formulario)
        formulario.save()
        return responder({"vehiculo": vehiculo_de(vehiculo, cliente, detalle=True)})

    patch = put


class VehiculoAlertasView(VistaVehiculo):
    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        filtro = FiltroAlertasForm(request.GET or None)
        datos = filtro.cleaned_data if filtro.is_valid() else {}
        consulta = selector_alertas.alertas_de_vehiculo(
            vehiculo, severidad=datos.get("severidad", ""), tipo=datos.get("tipo", "")
        )
        return responder(
            pagina_de(
                request,
                consulta,
                lambda alerta: alerta_de(alerta, True),
                preparar=lambda lista: anotar(lista, cliente.unidad_distancia),
            )
        )


class MetricasView(VistaVehiculo):
    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        dias = periodo_valido(request.GET.get("dias"), metricas.PERIODO_DEFECTO)
        datos = metricas.construir(cliente, vehiculo, dias)
        return responder(
            {
                "dias": datos["dias"],
                "periodos": [{"valor": valor, "texto": texto} for valor, texto in datos["periodos"]],
                "desde": datos["desde"],
                "hasta": datos["hasta"],
                "titular": datos["titular"],
                "kpi": datos["kpi"],
                "graficas": {nombre: grafica_de(g) for nombre, g in datos["graficas"].items()},
            }
        )
