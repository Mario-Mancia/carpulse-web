from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from apps.clientes.services.clientes import asegurar_cliente, guardar_perfil
from apps.core.services import plataforma
from apps.dispositivos.models import Dispositivo
from apps.dispositivos.services.dispositivos import ErrorDispositivos, vincular_dispositivo
from apps.notificaciones.services import avisos
from apps.notificaciones.services.recordatorios import revisar_si_toca
from apps.portal.customer import resumen
from apps.portal.customer.forms import AjustesForm, TarjetaForm, VehiculoForm
from apps.portal.filtros import FiltroAlertasForm
from apps.portal.mixins import ClienteRequeridoMixin
from apps.telemetria.presentacion import anotar
from apps.telemetria.selectors import alertas as selector_alertas
from apps.vehiculos.presentacion import monitores_legibles
from apps.vehiculos.selectors.vehiculos import vehiculo_de, vehiculos_de
from apps.vehiculos.services.vehiculos import asegurar_vehiculos

ALERTAS_POR_PAGINA = 25
SIN_ALERTAS = {"criticas": 0, "advertencias": 0}


def _maximo():
    configuracion = plataforma.configuracion()
    return configuracion.max_vehiculos_por_cliente if configuracion else 3


class PanelView(ClienteRequeridoMixin, View):
    template_name = "customer/panel.html"

    def get(self, request):
        cliente = asegurar_cliente(request.user)
        asegurar_vehiculos(cliente)
        avisos.intentar(revisar_si_toca, cliente)
        vehiculos = list(vehiculos_de(cliente))
        conteos = selector_alertas.conteo_por_vehiculo([v.pk for v in vehiculos], dias=7)
        for vehiculo in vehiculos:
            vehiculo.conteo = conteos.get(vehiculo.pk, SIN_ALERTAS)
        maximo = _maximo()
        return render(
            request,
            self.template_name,
            {
                "cliente": cliente,
                "vehiculos": vehiculos,
                "maximo": maximo,
                "puede_agregar": Dispositivo.objects.filter(cliente=cliente).count() < maximo,
            },
        )


class AgregarDispositivoView(ClienteRequeridoMixin, View):
    template_name = "customer/agregar_dispositivo.html"

    def get(self, request):
        return render(request, self.template_name, {"form": TarjetaForm(), "maximo": _maximo()})

    def post(self, request):
        cliente = asegurar_cliente(request.user)
        form = TarjetaForm(request.POST)
        if form.is_valid():
            try:
                vincular_dispositivo(
                    serial=form.cleaned_data["serial"], codigo=form.cleaned_data["codigo"], cliente=cliente
                )
            except ErrorDispositivos as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, "Dispositivo vinculado a tu cuenta.")
                return redirect("customer:panel")
        return render(request, self.template_name, {"form": form, "maximo": _maximo()}, status=400)


class AjustesView(ClienteRequeridoMixin, View):
    template_name = "customer/ajustes.html"

    def get(self, request):
        cliente = asegurar_cliente(request.user)
        return render(request, self.template_name, {"form": AjustesForm(instance=cliente), "cliente": cliente})

    def post(self, request):
        cliente = asegurar_cliente(request.user)
        form = AjustesForm(request.POST, instance=cliente)
        if form.is_valid():
            guardar_perfil(form)
            messages.success(request, "Tus ajustes se guardaron.")
            return redirect("customer:ajustes")
        return render(request, self.template_name, {"form": form, "cliente": cliente}, status=400)


class _VehiculoView(ClienteRequeridoMixin, View):
    """Base: carga el vehículo del cliente que inició sesión (404 si es de otro)."""

    def cargar(self, request, pk):
        cliente = asegurar_cliente(request.user)
        asegurar_vehiculos(cliente)
        vehiculo = vehiculo_de(cliente, pk)
        if vehiculo is None:
            raise Http404("Vehículo no encontrado.")
        return cliente, vehiculo


class VehiculoDetalleView(_VehiculoView):
    template_name = "customer/vehiculo_detalle.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        recientes = anotar(selector_alertas.alertas_de_vehiculo(vehiculo)[:10], cliente.unidad_distancia)
        return render(
            request,
            self.template_name,
            {
                "vehiculo": vehiculo,
                "dispositivo": vehiculo.dispositivo,
                "conteo": selector_alertas.conteo_de_vehiculo(vehiculo, dias=30),
                "alertas": recientes,
                "monitores": monitores_legibles(vehiculo.monitores),
                **resumen.construir(cliente, vehiculo),
            },
        )


class VehiculoEditarView(_VehiculoView):
    template_name = "customer/vehiculo_editar.html"

    def get(self, request, pk):
        _, vehiculo = self.cargar(request, pk)
        return render(request, self.template_name, {"form": VehiculoForm(instance=vehiculo), "vehiculo": vehiculo})

    def post(self, request, pk):
        _, vehiculo = self.cargar(request, pk)
        form = VehiculoForm(request.POST, instance=vehiculo)
        if form.is_valid():
            form.save()
            messages.success(request, "Los datos del vehículo se guardaron.")
            return redirect("customer:vehiculo_detalle", pk=vehiculo.pk)
        return render(request, self.template_name, {"form": form, "vehiculo": vehiculo}, status=400)


class VehiculoAlertasView(_VehiculoView):
    template_name = "customer/vehiculo_alertas.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        filtro = FiltroAlertasForm(request.GET or None)
        datos = filtro.cleaned_data if filtro.is_valid() else {}
        consulta = selector_alertas.alertas_de_vehiculo(
            vehiculo, severidad=datos.get("severidad", ""), tipo=datos.get("tipo", "")
        )
        pagina = Paginator(consulta, ALERTAS_POR_PAGINA).get_page(request.GET.get("pagina"))
        pagina.object_list = anotar(pagina.object_list, cliente.unidad_distancia)
        return render(request, self.template_name, {"vehiculo": vehiculo, "filtro": filtro, "pagina": pagina})
