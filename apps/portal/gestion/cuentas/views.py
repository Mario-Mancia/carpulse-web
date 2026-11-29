from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.auditoria import acciones
from apps.auditoria.selectors.registros import registros_para_panel, ultimo_registro
from apps.clientes.models import Cliente
from apps.clientes.selectors.clientes import clientes_para_panel, resumen_clientes
from apps.clientes.services import gestion as servicio_clientes
from apps.clientes.services.gestion import ErrorClientes
from apps.core.utiles import mensaje_de
from apps.dispositivos.models import Dispositivo
from apps.portal.gestion.cuentas.forms import (
    EmpleadoEditarForm,
    EmpleadoNuevoForm,
    FiltroAuditoriaForm,
    FiltroClientesForm,
    FiltroEmpleadosForm,
    MotivoSuspensionForm,
)
from apps.portal.mixins import AdministradorRequeridoMixin, OperadorRequeridoMixin
from apps.usuarios.constants import ESTADO_SUSPENDIDO
from apps.usuarios.models import Empleado
from apps.usuarios.selectors.personal import anotar_roles, empleados_para_panel, etiqueta_rol, rol_de
from apps.usuarios.services import personal as servicio_personal
from apps.usuarios.services.usuarios import ErrorUsuarios

POR_PAGINA = 25
ERRORES_PERSONAL = (ErrorUsuarios, ValidationError)


def _filtro(clase, request):
    formulario = clase(request.GET or None)
    return formulario, (formulario.cleaned_data if formulario.is_valid() else {})


# ---------- Empleados (solo Administrator) ----------

class EmpleadosView(AdministradorRequeridoMixin, View):
    template_name = "gestion/cuentas/empleados_lista.html"

    def get(self, request):
        filtro, datos = _filtro(FiltroEmpleadosForm, request)
        consulta = empleados_para_panel(datos.get("q", ""), datos.get("rol", ""), datos.get("estado", ""))
        pagina = Paginator(consulta, POR_PAGINA).get_page(request.GET.get("pagina"))
        pagina.object_list = anotar_roles(pagina.object_list)
        return render(request, self.template_name, {"filtro": filtro, "pagina": pagina})


class EmpleadoNuevoView(AdministradorRequeridoMixin, View):
    template_name = "gestion/cuentas/empleado_form.html"

    def get(self, request):
        return render(request, self.template_name, {"form": EmpleadoNuevoForm()})

    def post(self, request):
        form = EmpleadoNuevoForm(request.POST)
        if form.is_valid():
            datos = form.cleaned_data
            try:
                usuario, clave = servicio_personal.crear_personal(
                    actor=request.user,
                    correo=datos["correo"],
                    nombres=datos["nombres"],
                    apellidos=datos["apellidos"],
                    telefono=datos["telefono"],
                    rol=datos["rol"],
                    codigo_empleado=datos["codigo_empleado"],
                    cargo=datos["cargo"],
                    fecha_contratacion=datos["fecha_contratacion"],
                    clave=datos["clave"],
                )
            except ERRORES_PERSONAL as error:
                form.add_error(None, mensaje_de(error))
            else:
                return render(
                    request,
                    "gestion/cuentas/empleado_resultado.html",
                    {"usuario": usuario, "clave": clave, "motivo": "alta"},
                )
        return render(request, self.template_name, {"form": form}, status=400)


class _EmpleadoMixin:
    def empleado(self, pk):
        return get_object_or_404(Empleado.objects.select_related("usuario__estado"), usuario_id=pk)


class EmpleadoDetalleView(_EmpleadoMixin, AdministradorRequeridoMixin, View):
    template_name = "gestion/cuentas/empleado_detalle.html"

    def _contexto(self, request, empleado, form):
        return {
            "empleado": empleado,
            "usuario": empleado.usuario,
            "rol_etiqueta": etiqueta_rol(rol_de(empleado.usuario)),
            "es_propio": empleado.usuario_id == request.user.pk,
            "form": form,
        }

    def get(self, request, pk):
        empleado = self.empleado(pk)
        usuario = empleado.usuario
        form = EmpleadoEditarForm(
            initial={
                "nombres": usuario.nombres,
                "apellidos": usuario.apellidos,
                "telefono": usuario.telefono,
                "estado": usuario.estado_id,
                "rol": rol_de(usuario),
                "codigo_empleado": empleado.codigo_empleado,
                "cargo": empleado.cargo,
                "fecha_contratacion": empleado.fecha_contratacion,
                "empleado_activo": empleado.activo,
            }
        )
        return render(request, self.template_name, self._contexto(request, empleado, form))

    def post(self, request, pk):
        empleado = self.empleado(pk)
        form = EmpleadoEditarForm(request.POST)
        if form.is_valid():
            try:
                servicio_personal.editar_personal(request.user, empleado.usuario_id, form.cleaned_data)
            except ERRORES_PERSONAL as error:
                form.add_error(None, mensaje_de(error))
            else:
                messages.success(request, "Los datos del empleado se guardaron.")
                return redirect("gestion:empleado_detalle", pk=pk)
        return render(request, self.template_name, self._contexto(request, empleado, form), status=400)


class EmpleadoClaveView(_EmpleadoMixin, AdministradorRequeridoMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        empleado = self.empleado(pk)
        try:
            clave = servicio_personal.restablecer_clave(request.user, empleado.usuario_id)
        except ERRORES_PERSONAL as error:
            messages.error(request, mensaje_de(error))
            return redirect("gestion:empleado_detalle", pk=pk)
        return render(
            request,
            "gestion/cuentas/empleado_resultado.html",
            {"usuario": empleado.usuario, "clave": clave, "motivo": "restablecida"},
        )


# ---------- Clientes (Operator y Administrator) ----------

class ClientesView(OperadorRequeridoMixin, View):
    template_name = "gestion/cuentas/clientes_lista.html"

    def get(self, request):
        filtro, datos = _filtro(FiltroClientesForm, request)
        consulta = clientes_para_panel(datos.get("q", ""), datos.get("estado", ""))
        pagina = Paginator(consulta, POR_PAGINA).get_page(request.GET.get("pagina"))
        return render(
            request, self.template_name, {"filtro": filtro, "pagina": pagina, "resumen": resumen_clientes()}
        )


class ClienteDetalleView(OperadorRequeridoMixin, View):
    template_name = "gestion/cuentas/cliente_detalle.html"

    def get(self, request, pk):
        cliente = get_object_or_404(Cliente.objects.select_related("usuario__estado"), pk=pk)
        suspension = None
        if cliente.usuario.estado_id == ESTADO_SUSPENDIDO:
            suspension = ultimo_registro(acciones.CLIENTE_SUSPENDIDO, "cliente", cliente.pk)
        return render(
            request,
            self.template_name,
            {
                "cliente": cliente,
                "usuario": cliente.usuario,
                "dispositivos": Dispositivo.objects.filter(cliente=cliente).select_related("vehiculo"),
                "suspension": suspension,
                "form_suspension": MotivoSuspensionForm(),
            },
        )


class _AccionClienteView(OperadorRequeridoMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        get_object_or_404(Cliente, pk=pk)
        try:
            self.ejecutar(request, pk)
        except ErrorClientes as error:
            messages.error(request, str(error))
        return redirect("gestion:cliente_detalle", pk=pk)

    def ejecutar(self, request, pk):
        raise NotImplementedError


class ClienteSuspenderView(_AccionClienteView):
    def ejecutar(self, request, pk):
        form = MotivoSuspensionForm(request.POST)
        if not form.is_valid():
            raise ErrorClientes("Indique el motivo de la suspensión (máximo 200 caracteres).")
        servicio_clientes.suspender(pk, request.user, form.cleaned_data["motivo"])
        messages.success(request, "Cuenta suspendida. El cliente ya no puede ingresar.")


class ClienteReactivarView(_AccionClienteView):
    def ejecutar(self, request, pk):
        servicio_clientes.reactivar(pk, request.user)
        messages.success(request, "Cuenta reactivada.")


# ---------- Auditoría (solo Administrator) ----------

class AuditoriaView(AdministradorRequeridoMixin, View):
    template_name = "gestion/cuentas/auditoria.html"

    def get(self, request):
        filtro, datos = _filtro(FiltroAuditoriaForm, request)
        consulta = registros_para_panel(datos.get("q", ""), datos.get("accion", ""))
        pagina = Paginator(consulta, 50).get_page(request.GET.get("pagina"))
        registros = list(pagina.object_list)
        for registro in registros:
            registro.accion_etiqueta = acciones.etiqueta(registro.accion)
        pagina.object_list = registros
        return render(request, self.template_name, {"filtro": filtro, "pagina": pagina})
