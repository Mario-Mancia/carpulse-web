from django.contrib import messages
from django.shortcuts import redirect, render
from django.views import View

from apps.clientes.services.clientes import asegurar_cliente, guardar_perfil
from apps.core.services import plataforma
from apps.dispositivos.models import Dispositivo
from apps.dispositivos.services.dispositivos import ErrorDispositivos, vincular_dispositivo
from apps.portal.customer.forms import AjustesForm, TarjetaForm
from apps.portal.mixins import ClienteRequeridoMixin


def _maximo():
    configuracion = plataforma.configuracion()
    return configuracion.max_vehiculos_por_cliente if configuracion else 3


class PanelView(ClienteRequeridoMixin, View):
    template_name = "customer/panel.html"

    def get(self, request):
        cliente = asegurar_cliente(request.user)
        dispositivos = Dispositivo.objects.filter(cliente=cliente).select_related("lote").order_by("vinculado_en")
        maximo = _maximo()
        return render(
            request,
            self.template_name,
            {
                "cliente": cliente,
                "dispositivos": dispositivos,
                "maximo": maximo,
                "puede_agregar": len(dispositivos) < maximo,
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
