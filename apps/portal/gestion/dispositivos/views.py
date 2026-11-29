import csv
import io

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.core.utiles import mensaje_de
from apps.dispositivos.models import Dispositivo, LoteTarjetas
from apps.dispositivos.selectors import dispositivos as selector
from apps.dispositivos.services import dispositivos as servicio
from apps.dispositivos.services.dispositivos import ErrorDispositivos
from apps.portal.gestion.dispositivos.forms import (
    DesvincularForm,
    FiltroDispositivosForm,
    LoteForm,
    MotivoBloqueoForm,
)
from apps.portal.filtros import FiltroAlertasForm
from apps.portal.mixins import AdministradorRequeridoMixin, OperadorRequeridoMixin
from apps.telemetria.presentacion import anotar
from apps.telemetria.selectors import alertas as selector_alertas
from apps.usuarios.constants import GRUPO_ADMINISTRADOR

POR_PAGINA = 25


class ListaView(OperadorRequeridoMixin, View):
    template_name = "gestion/dispositivos/lista.html"

    def get(self, request):
        filtro = FiltroDispositivosForm(request.GET or None)
        datos = filtro.cleaned_data if filtro.is_valid() else {}
        consulta = selector.dispositivos_para_panel(
            busqueda=datos.get("q", ""), estado=datos.get("estado", ""), lote=datos.get("lote")
        )
        pagina = Paginator(consulta, POR_PAGINA).get_page(request.GET.get("pagina"))
        return render(
            request,
            self.template_name,
            {"filtro": filtro, "pagina": pagina, "resumen": selector.resumen_dispositivos()},
        )


class DetalleView(OperadorRequeridoMixin, View):
    template_name = "gestion/dispositivos/detalle.html"

    def get(self, request, pk):
        dispositivo = get_object_or_404(Dispositivo.objects.select_related("cliente", "lote"), pk=pk)
        return render(
            request,
            self.template_name,
            {
                "dispositivo": dispositivo,
                "eventos": selector.eventos_de(dispositivo),
                "actividad": selector_alertas.actividad_de_dispositivo(dispositivo),
                "sincronizaciones": selector_alertas.ultimas_sincronizaciones(dispositivo),
                "es_administrador": request.user.tiene_algun_rol((GRUPO_ADMINISTRADOR,)),
                "form_bloqueo": MotivoBloqueoForm(),
                "form_desvincular": DesvincularForm(),
            },
        )


class AlertasView(AdministradorRequeridoMixin, View):
    """Historial de alertas de un dispositivo. Solo Administrator: el operador ve únicamente cifras."""

    template_name = "gestion/dispositivos/alertas.html"

    def get(self, request, pk):
        dispositivo = get_object_or_404(Dispositivo.objects.select_related("cliente"), pk=pk)
        filtro = FiltroAlertasForm(request.GET or None)
        datos = filtro.cleaned_data if filtro.is_valid() else {}
        consulta = selector_alertas.alertas_de_dispositivo(
            dispositivo, severidad=datos.get("severidad", ""), tipo=datos.get("tipo", "")
        )
        pagina = Paginator(consulta.select_related("vehiculo"), POR_PAGINA).get_page(request.GET.get("pagina"))
        unidad = dispositivo.cliente.unidad_distancia if dispositivo.cliente else "KM"
        pagina.object_list = anotar(pagina.object_list, unidad)
        return render(request, self.template_name, {"dispositivo": dispositivo, "filtro": filtro, "pagina": pagina})


class _AccionView(View):
    """POST que ejecuta un servicio sobre un dispositivo y vuelve al detalle."""

    http_method_names = ["post"]

    def post(self, request, pk):
        get_object_or_404(Dispositivo, pk=pk)
        try:
            self.ejecutar(request, pk)
        except ErrorDispositivos as error:
            messages.error(request, str(error))
        return redirect("gestion:dispositivo_detalle", pk=pk)

    def ejecutar(self, request, pk):
        raise NotImplementedError


class BloquearView(OperadorRequeridoMixin, _AccionView):
    def ejecutar(self, request, pk):
        form = MotivoBloqueoForm(request.POST)
        if not form.is_valid():
            raise ErrorDispositivos("Indique el motivo del bloqueo (máximo 200 caracteres).")
        servicio.bloquear(pk, request.user, form.cleaned_data["motivo"])
        messages.success(request, "Dispositivo bloqueado.")


class DesbloquearView(OperadorRequeridoMixin, _AccionView):
    def ejecutar(self, request, pk):
        servicio.desbloquear(pk, request.user)
        messages.success(request, "Dispositivo desbloqueado.")


class DesvincularView(AdministradorRequeridoMixin, _AccionView):
    def ejecutar(self, request, pk):
        form = DesvincularForm(request.POST)
        if not form.is_valid():
            raise ErrorDispositivos("Marque la casilla de confirmación para desvincular.")
        servicio.desvincular(pk, request.user, form.cleaned_data["nota"])
        messages.success(request, "Dispositivo desvinculado del cliente.")


class LotesView(AdministradorRequeridoMixin, View):
    """Lotes de tarjetas (solo Administrator). Los códigos se muestran UNA sola vez."""

    template_name = "gestion/lotes/lista.html"

    def _contexto(self, form):
        return {"form": form, "lotes": LoteTarjetas.objects.select_related("creado_por")[:50]}

    def get(self, request):
        return render(request, self.template_name, self._contexto(LoteForm()))

    def post(self, request):
        form = LoteForm(request.POST)
        if form.is_valid():
            datos = form.cleaned_data
            try:
                lote, tarjetas = servicio.crear_lote(
                    nombre=datos["nombre"],
                    cantidad=datos["cantidad"],
                    actor=request.user,
                    notas=datos["notas"],
                    serial_manual=datos["serial_manual"],
                )
            except (ErrorDispositivos, ValidationError) as error:
                form.add_error(None, mensaje_de(error))
            else:
                salida = io.StringIO()
                escritor = csv.writer(salida)
                escritor.writerow(["serial", "codigo"])
                escritor.writerows(tarjetas)
                return render(
                    request,
                    "gestion/lotes/resultado.html",
                    {"lote": lote, "tarjetas": tarjetas, "csv_texto": salida.getvalue()},
                )
        return render(request, self.template_name, self._contexto(form), status=400)
