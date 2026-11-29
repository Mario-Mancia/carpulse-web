from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.presentacion import anotar_estados, anotar_mantenimientos, anotar_recargas, anotar_tramos
from apps.control.selectors import control as selector
from apps.control.services import registros as servicio
from apps.control.services.registros import ErrorControl
from apps.core.unidades import de_km, texto_consumo, texto_costo, texto_distancia, texto_volumen
from apps.core.utiles import mensaje_de
from apps.portal.customer.control_forms import (
    FiltroMantenimientosForm,
    MantenimientoForm,
    RecargaForm,
    RecordatorioForm,
)
from apps.portal.customer.views import _VehiculoView

POR_PAGINA = 25
TRAMOS_VISIBLES = 5


class ControlView(_VehiculoView):
    template_name = "customer/control/control.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        ud, uv = cliente.unidad_distancia, cliente.unidad_volumen
        estados = [e for e in selector.estados_recordatorios(vehiculo) if e.estado != "pausado"]
        anotar_estados(estados, cliente)
        resumen = selector.consumo(vehiculo)
        gastos = selector.gastos(vehiculo)
        kilometraje = selector.kilometraje(vehiculo)
        km = kilometraje.km
        return render(
            request,
            self.template_name,
            {
                "vehiculo": vehiculo,
                "km_actual_texto": texto_distancia(km, ud) if km is not None else None,
                "km_origen": kilometraje.origen,
                "km_actualizado": kilometraje.actualizado_en,
                "km_dispositivo_obsoleto": kilometraje.dispositivo_obsoleto,
                "estados": estados,
                "vencidos": sum(1 for e in estados if e.estado == "vencido"),
                "proximos": sum(1 for e in estados if e.estado == "proximo"),
                "mantenimientos": anotar_mantenimientos(selector.mantenimientos_de(vehiculo)[:5], cliente),
                "recargas": anotar_recargas(selector.recargas_de(vehiculo)[:5], cliente),
                "tramos": anotar_tramos(resumen.tramos[-TRAMOS_VISIBLES:][::-1], cliente),
                "consumo_promedio": texto_consumo(resumen.km_total, resumen.litros_total, ud, uv) if resumen.tramos else None,
                "consumo_ultimo": resumen.ultimo and texto_consumo(resumen.ultimo.km, resumen.ultimo.litros, ud, uv),
                "gasto_mantenimiento": texto_costo(gastos["mantenimiento"]),
                "gasto_combustible": texto_costo(gastos["combustible"]),
                "gasto_total": texto_costo(gastos["total"]),
                "litros_12m": texto_volumen(gastos["litros"], uv),
            },
        )


# ---------- Listas ----------

class MantenimientosView(_VehiculoView):
    template_name = "customer/control/mantenimientos.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        filtro = FiltroMantenimientosForm(request.GET or None)
        tipo = filtro.cleaned_data.get("tipo", "") if filtro.is_valid() else ""
        pagina = Paginator(selector.mantenimientos_de(vehiculo, tipo), POR_PAGINA).get_page(request.GET.get("pagina"))
        pagina.object_list = anotar_mantenimientos(pagina.object_list, cliente)
        return render(request, self.template_name, {"vehiculo": vehiculo, "filtro": filtro, "pagina": pagina})


class RecargasView(_VehiculoView):
    template_name = "customer/control/recargas.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        pagina = Paginator(selector.recargas_de(vehiculo), POR_PAGINA).get_page(request.GET.get("pagina"))
        pagina.object_list = anotar_recargas(pagina.object_list, cliente)
        return render(request, self.template_name, {"vehiculo": vehiculo, "pagina": pagina})


class RecordatoriosView(_VehiculoView):
    template_name = "customer/control/recordatorios.html"

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        estados = anotar_estados(selector.estados_recordatorios(vehiculo), cliente)
        return render(request, self.template_name, {"vehiculo": vehiculo, "estados": estados})


class RecordatoriosSugeridosView(_VehiculoView):
    http_method_names = ["post"]

    def post(self, request, pk):
        _, vehiculo = self.cargar(request, pk)
        try:
            creados = servicio.cargar_plan_sugerido(vehiculo)
        except ErrorControl as error:
            messages.error(request, str(error))
        else:
            if creados:
                messages.success(request, f"Se agregaron {creados} recordatorios sugeridos. Ajuste los intervalos según su manual.")
            else:
                messages.info(request, "Ya tiene todos los recordatorios sugeridos.")
        return redirect("customer:recordatorios", pk=vehiculo.pk)


# ---------- Alta y edición ----------

class _FormularioRegistro(_VehiculoView):
    """Base de las pantallas de alta y edición. `reg` es el id del registro cuando se edita."""

    modelo = None
    form_class = None
    template_name = "customer/control/registro_form.html"
    url_lista = ""
    titulo_nuevo = ""
    titulo_editar = ""
    mensaje_nuevo = "Registro guardado."
    mensaje_editar = "Los cambios se guardaron."

    def crear(self, vehiculo, datos):
        raise NotImplementedError

    def actualizar(self, objeto, datos):
        raise NotImplementedError

    km_del_dispositivo = False  # las pantallas con kilometraje lo rellenan con el odómetro del dispositivo

    def inicial_nuevo(self, cliente, vehiculo):
        inicial = {"fecha": timezone.localdate()}
        if self.km_del_dispositivo:
            km = selector.odometro_vigente(vehiculo)
            if km is not None:
                inicial["kilometraje"] = de_km(km, cliente.unidad_distancia)
        return inicial

    def _objeto(self, vehiculo, reg):
        return get_object_or_404(self.modelo, vehiculo=vehiculo, pk=reg) if reg else None

    def _mostrar(self, request, vehiculo, form, objeto, status=200):
        return render(
            request,
            self.template_name,
            {
                "vehiculo": vehiculo,
                "form": form,
                "objeto": objeto,
                "titulo": self.titulo_editar if objeto else self.titulo_nuevo,
                "volver": reverse(self.url_lista, args=[vehiculo.pk]),
            },
            status=status,
        )

    def get(self, request, pk, reg=None):
        cliente, vehiculo = self.cargar(request, pk)
        objeto = self._objeto(vehiculo, reg)
        inicial = self.form_class.inicial(objeto, cliente) if objeto else self.inicial_nuevo(cliente, vehiculo)
        form = self.form_class(cliente=cliente, initial=inicial)
        if not objeto and self.km_del_dispositivo and "kilometraje" in inicial:
            form.fields["kilometraje"].help_text = (
                "Se tomó del odómetro del dispositivo. Corríjalo si no coincide con el tablero."
            )
        return self._mostrar(request, vehiculo, form, objeto)

    def post(self, request, pk, reg=None):
        cliente, vehiculo = self.cargar(request, pk)
        objeto = self._objeto(vehiculo, reg)
        form = self.form_class(request.POST, cliente=cliente)
        if form.is_valid():
            try:
                if objeto:
                    self.actualizar(objeto, form.cleaned_data)
                else:
                    self.crear(vehiculo, form.cleaned_data)
            except ErrorControl as error:
                form.add_error(None, str(error))
            except ValidationError as error:
                form.add_error(None, mensaje_de(error))
            else:
                messages.success(request, self.mensaje_editar if objeto else self.mensaje_nuevo)
                return redirect(self.url_lista, pk=vehiculo.pk)
        return self._mostrar(request, vehiculo, form, objeto, status=400)


class MantenimientoFormularioView(_FormularioRegistro):
    modelo = Mantenimiento
    form_class = MantenimientoForm
    url_lista = "customer:mantenimientos"
    titulo_nuevo = "Registrar servicio"
    titulo_editar = "Editar servicio"
    mensaje_nuevo = "Servicio registrado."
    km_del_dispositivo = True

    def crear(self, vehiculo, datos):
        return servicio.crear_mantenimiento(vehiculo, datos)

    def actualizar(self, objeto, datos):
        return servicio.actualizar_mantenimiento(objeto, datos)


class RecargaFormularioView(_FormularioRegistro):
    modelo = Recarga
    form_class = RecargaForm
    url_lista = "customer:recargas"
    titulo_nuevo = "Registrar recarga de combustible"
    titulo_editar = "Editar recarga"
    mensaje_nuevo = "Recarga registrada."
    km_del_dispositivo = True

    def crear(self, vehiculo, datos):
        return servicio.crear_recarga(vehiculo, datos)

    def actualizar(self, objeto, datos):
        return servicio.actualizar_recarga(objeto, datos)


class RecordatorioFormularioView(_FormularioRegistro):
    modelo = Recordatorio
    form_class = RecordatorioForm
    url_lista = "customer:recordatorios"
    titulo_nuevo = "Nuevo recordatorio"
    titulo_editar = "Editar recordatorio"
    mensaje_nuevo = "Recordatorio guardado."

    def inicial_nuevo(self, cliente, vehiculo):
        return {}

    def crear(self, vehiculo, datos):
        return servicio.crear_recordatorio(vehiculo, datos)

    def actualizar(self, objeto, datos):
        return servicio.actualizar_recordatorio(objeto, datos)


# ---------- Baja ----------

class _EliminarRegistro(_VehiculoView):
    modelo = None
    template_name = "customer/control/confirmar_eliminar.html"
    url_lista = ""
    mensaje = "Registro eliminado."

    def eliminar(self, objeto):
        raise NotImplementedError

    def get(self, request, pk, reg):
        _, vehiculo = self.cargar(request, pk)
        objeto = get_object_or_404(self.modelo, vehiculo=vehiculo, pk=reg)
        return render(
            request,
            self.template_name,
            {"vehiculo": vehiculo, "objeto": objeto, "volver": reverse(self.url_lista, args=[vehiculo.pk])},
        )

    def post(self, request, pk, reg):
        _, vehiculo = self.cargar(request, pk)
        objeto = get_object_or_404(self.modelo, vehiculo=vehiculo, pk=reg)
        try:
            self.eliminar(objeto)
        except ErrorControl as error:
            messages.error(request, str(error))
        else:
            messages.success(request, self.mensaje)
        return redirect(self.url_lista, pk=vehiculo.pk)


class MantenimientoEliminarView(_EliminarRegistro):
    modelo = Mantenimiento
    url_lista = "customer:mantenimientos"
    mensaje = "Servicio eliminado."

    def eliminar(self, objeto):
        servicio.eliminar_mantenimiento(objeto)


class RecargaEliminarView(_EliminarRegistro):
    modelo = Recarga
    url_lista = "customer:recargas"
    mensaje = "Recarga eliminada."

    def eliminar(self, objeto):
        servicio.eliminar_recarga(objeto)


class RecordatorioEliminarView(_EliminarRegistro):
    modelo = Recordatorio
    url_lista = "customer:recordatorios"
    mensaje = "Recordatorio eliminado."

    def eliminar(self, objeto):
        servicio.eliminar_recordatorio(objeto)
