"""Control del vehículo: servicios, recargas de combustible y recordatorios de mantenimiento.

Los números de distancia y volumen se envían y se reciben en las unidades del cliente (km o millas, litros o galones),
igual que en la web. `valores` de cada respuesta trae el registro listo para rellenar el formulario de edición.
"""
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.presentacion import anotar_estados, anotar_mantenimientos, anotar_recargas, anotar_tramos
from apps.control.selectors import control as selector
from apps.control.services import registros as servicio
from apps.control.services.registros import ErrorControl
from apps.core.unidades import de_km, texto_consumo, texto_costo, texto_distancia, texto_volumen
from apps.movil import errores
from apps.movil.errores import validar
from apps.movil.respuestas import pagina_de, responder
from apps.movil.serializadores import (
    estado_de,
    mantenimiento_de,
    recarga_de,
    recordatorio_de,
    tramo_de,
)
from apps.movil.views.vehiculos import VistaVehiculo
from apps.portal.customer.control_forms import (
    FiltroMantenimientosForm,
    MantenimientoForm,
    RecargaForm,
    RecordatorioForm,
)

RECIENTES = 5
TRAMOS_VISIBLES = 5


class ControlView(VistaVehiculo):
    """El resumen de la pantalla Control: kilometraje, recordatorios, últimos registros, rendimiento y gastos."""

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        ud, uv = cliente.unidad_distancia, cliente.unidad_volumen
        estados = [e for e in selector.estados_recordatorios(vehiculo) if e.estado != "pausado"]
        anotar_estados(estados, cliente)
        consumo = selector.consumo(vehiculo)
        gastos = selector.gastos(vehiculo)
        kilometraje = selector.kilometraje(vehiculo)
        km = kilometraje.km
        return responder(
            {
                "kilometraje": {
                    "km": km,
                    "texto": texto_distancia(km, ud) if km is not None else None,
                    "origen": kilometraje.origen,
                    "actualizado_en": kilometraje.actualizado_en,
                    "dispositivo_obsoleto": kilometraje.dispositivo_obsoleto,
                },
                "recordatorios": [estado_de(e) for e in estados],
                "vencidos": sum(1 for e in estados if e.estado == "vencido"),
                "proximos": sum(1 for e in estados if e.estado == "proximo"),
                "mantenimientos": [
                    mantenimiento_de(m)
                    for m in anotar_mantenimientos(selector.mantenimientos_de(vehiculo)[:RECIENTES], cliente)
                ],
                "recargas": [
                    recarga_de(r) for r in anotar_recargas(selector.recargas_de(vehiculo)[:RECIENTES], cliente)
                ],
                "tramos": [
                    tramo_de(t) for t in anotar_tramos(consumo.tramos[-TRAMOS_VISIBLES:][::-1], cliente)
                ],
                "consumo_promedio": texto_consumo(consumo.km_total, consumo.litros_total, ud, uv) if consumo.tramos else None,
                "consumo_ultimo": consumo.ultimo and texto_consumo(consumo.ultimo.km, consumo.ultimo.litros, ud, uv),
                "gastos": {
                    "mantenimiento": gastos["mantenimiento"],
                    "mantenimiento_texto": texto_costo(gastos["mantenimiento"]),
                    "combustible": gastos["combustible"],
                    "combustible_texto": texto_costo(gastos["combustible"]),
                    "total": gastos["total"],
                    "total_texto": texto_costo(gastos["total"]),
                    "litros_12m": gastos["litros"],
                    "litros_12m_texto": texto_volumen(gastos["litros"], uv),
                    "dias": 365,
                },
            }
        )


class _Registros(VistaVehiculo):
    """Base de las tres clases de registro: cada una define su modelo, su formulario y cómo se guarda."""

    modelo = None
    form_class = None
    clave = ""
    km_del_dispositivo = False

    def anotar(self, lista, cliente):
        return list(lista)

    def serializar(self, objeto):
        raise NotImplementedError

    def crear(self, vehiculo, datos):
        raise NotImplementedError

    def actualizar(self, objeto, datos):
        raise NotImplementedError

    def eliminar(self, objeto):
        raise NotImplementedError

    def inicial_nuevo(self, cliente, vehiculo):
        inicial = {"fecha": timezone.localdate()}
        if self.km_del_dispositivo:
            km = selector.odometro_vigente(vehiculo)
            if km is not None:
                inicial["kilometraje"] = de_km(km, cliente.unidad_distancia)
        return inicial

    def salida(self, objeto, cliente):
        objeto = self.anotar([objeto], cliente)[0]
        return {"registro": self.serializar(objeto), "valores": self.form_class.inicial(objeto, cliente)}

    def objeto_de(self, vehiculo, reg):
        return get_object_or_404(self.modelo, vehiculo=vehiculo, pk=reg)

    def guardar(self, funcion, *argumentos):
        """Aplica una operación del servicio y traduce sus errores de negocio a respuestas 400."""
        try:
            return funcion(*argumentos)
        except ErrorControl as error:
            raise errores.regla(str(error))
        except ValidationError as error:
            raise errores.de_validacion(error)


class RegistrosView(_Registros):
    """GET: la lista (paginada). POST: crea un registro."""

    def consulta(self, request, vehiculo):
        raise NotImplementedError

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        return responder(
            pagina_de(
                request,
                self.consulta(request, vehiculo),
                self.serializar,
                preparar=lambda lista: self.anotar(lista, cliente),
            )
        )

    def post(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        datos = validar(self.form_class(self.cuerpo(request), cliente=cliente))
        objeto = self.guardar(self.crear, vehiculo, datos)
        return responder(self.salida(objeto, cliente), 201)


class RegistroNuevoView(_Registros):
    """Los valores con los que conviene abrir el formulario de alta (fecha de hoy, kilometraje del dispositivo...)."""

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        return responder({"valores": self.inicial_nuevo(cliente, vehiculo)})


class RegistroDetalleView(_Registros):
    """GET: un registro. PUT/PATCH: lo edita (lo que no se envía se conserva). DELETE: lo elimina."""

    def get(self, request, pk, reg):
        cliente, vehiculo = self.cargar(request, pk)
        return responder(self.salida(self.objeto_de(vehiculo, reg), cliente))

    def put(self, request, pk, reg):
        cliente, vehiculo = self.cargar(request, pk)
        objeto = self.objeto_de(vehiculo, reg)
        datos = {**self.form_class.inicial(objeto, cliente), **self.cuerpo(request)}
        limpios = validar(self.form_class(datos, cliente=cliente))
        objeto = self.guardar(self.actualizar, objeto, limpios)
        return responder(self.salida(objeto, cliente))

    patch = put

    def delete(self, request, pk, reg):
        _, vehiculo = self.cargar(request, pk)
        self.guardar(self.eliminar, self.objeto_de(vehiculo, reg))
        return responder({"ok": True})


class RegistroEliminarView(RegistroDetalleView):
    """Lo mismo que DELETE, pero con POST (la app móvil no siempre puede enviar DELETE)."""

    http_method_names = ["post", "options"]

    def post(self, request, pk, reg):
        return self.delete(request, pk, reg)


# ---------- Servicios (mantenimientos) ----------

class _Mantenimiento:
    modelo = Mantenimiento
    form_class = MantenimientoForm
    km_del_dispositivo = True

    def anotar(self, lista, cliente):
        return anotar_mantenimientos(lista, cliente)

    def serializar(self, objeto):
        return mantenimiento_de(objeto)

    def crear(self, vehiculo, datos):
        return servicio.crear_mantenimiento(vehiculo, datos)

    def actualizar(self, objeto, datos):
        return servicio.actualizar_mantenimiento(objeto, datos)

    def eliminar(self, objeto):
        servicio.eliminar_mantenimiento(objeto)


class MantenimientosView(_Mantenimiento, RegistrosView):
    def consulta(self, request, vehiculo):
        filtro = FiltroMantenimientosForm(request.GET or None)
        tipo = filtro.cleaned_data.get("tipo", "") if filtro.is_valid() else ""
        return selector.mantenimientos_de(vehiculo, tipo)


class MantenimientoNuevoView(_Mantenimiento, RegistroNuevoView):
    pass


class MantenimientoDetalleView(_Mantenimiento, RegistroDetalleView):
    pass


class MantenimientoEliminarView(_Mantenimiento, RegistroEliminarView):
    pass


# ---------- Recargas de combustible ----------

class _Recarga:
    modelo = Recarga
    form_class = RecargaForm
    km_del_dispositivo = True

    def anotar(self, lista, cliente):
        return anotar_recargas(lista, cliente)

    def serializar(self, objeto):
        return recarga_de(objeto)

    def crear(self, vehiculo, datos):
        return servicio.crear_recarga(vehiculo, datos)

    def actualizar(self, objeto, datos):
        return servicio.actualizar_recarga(objeto, datos)

    def eliminar(self, objeto):
        servicio.eliminar_recarga(objeto)


class RecargasView(_Recarga, RegistrosView):
    def consulta(self, request, vehiculo):
        return selector.recargas_de(vehiculo)


class RecargaNuevaView(_Recarga, RegistroNuevoView):
    pass


class RecargaDetalleView(_Recarga, RegistroDetalleView):
    pass


class RecargaEliminarView(_Recarga, RegistroEliminarView):
    pass


# ---------- Recordatorios ----------

class _Recordatorio:
    modelo = Recordatorio
    form_class = RecordatorioForm

    def inicial_nuevo(self, cliente, vehiculo):
        return {}

    def serializar(self, objeto):
        return recordatorio_de(objeto)

    def crear(self, vehiculo, datos):
        return servicio.crear_recordatorio(vehiculo, datos)

    def actualizar(self, objeto, datos):
        return servicio.actualizar_recordatorio(objeto, datos)

    def eliminar(self, objeto):
        servicio.eliminar_recordatorio(objeto)


class RecordatoriosView(_Recordatorio, RegistrosView):
    """Los recordatorios con su estado (al día, próximo, vencido...), igual que en la web. No se pagina."""

    def get(self, request, pk):
        cliente, vehiculo = self.cargar(request, pk)
        estados = anotar_estados(selector.estados_recordatorios(vehiculo), cliente)
        return responder({"recordatorios": [estado_de(e) for e in estados]})


class RecordatorioNuevoView(_Recordatorio, RegistroNuevoView):
    pass


class RecordatorioDetalleView(_Recordatorio, RegistroDetalleView):
    pass


class RecordatorioEliminarView(_Recordatorio, RegistroEliminarView):
    pass


class RecordatoriosSugeridosView(VistaVehiculo):
    """Agrega el plan de recordatorios sugerido (los que todavía no tenga)."""

    http_method_names = ["post", "options"]

    def post(self, request, pk):
        _, vehiculo = self.cargar(request, pk)
        try:
            creados = servicio.cargar_plan_sugerido(vehiculo)
        except ErrorControl as error:
            raise errores.regla(str(error))
        if creados:
            mensaje = f"Se agregaron {creados} recordatorios sugeridos. Ajusta los intervalos según el manual de tu vehículo."
        else:
            mensaje = "Ya tienes todos los recordatorios sugeridos."
        return responder({"creados": creados, "mensaje": mensaje})
