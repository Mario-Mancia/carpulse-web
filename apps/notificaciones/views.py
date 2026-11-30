"""Vistas de las notificaciones: lista, campana (fragmento y contador) y acciones. Sirven a cualquier persona con sesión."""
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from apps.notificaciones.selectors import notificaciones as selector
from apps.notificaciones.services import avisos, notificaciones as servicio, recordatorios

POR_PAGINA = 20
RECIENTES = 6


def _destino_seguro(request, candidato, por_defecto):
    """Solo se redirige a rutas de este mismo sitio."""
    if candidato and url_has_allowed_host_and_scheme(
        candidato, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidato
    return por_defecto


def _revisar_recordatorios(request):
    """Los clientes ven al día sus recordatorios cuando entran a sus avisos (a lo sumo una vez cada 15 minutos)."""
    cliente = getattr(request.user, "cliente", None)
    if cliente is not None and not request.user.es_personal:
        avisos.intentar(recordatorios.revisar_si_toca, cliente)


class ListaView(LoginRequiredMixin, View):
    template_name = "notificaciones/lista.html"

    def get(self, request):
        _revisar_recordatorios(request)
        solo_sin_leer = request.GET.get("filtro") == "sin_leer"
        consulta = selector.no_leidas(request.user) if solo_sin_leer else selector.de_usuario(request.user)
        pagina = Paginator(consulta, POR_PAGINA).get_page(request.GET.get("pagina"))
        return render(
            request,
            self.template_name,
            {
                "pagina": pagina,
                "solo_sin_leer": solo_sin_leer,
                "total_sin_leer": selector.cantidad_no_leidas(request.user),
            },
        )


class RecientesView(LoginRequiredMixin, View):
    """Fragmento HTML del menú de la campana: se pide solo cuando la persona lo abre."""

    def get(self, request):
        _revisar_recordatorios(request)
        return render(
            request,
            "notificaciones/_recientes.html",
            {
                "recientes": selector.recientes(request.user, RECIENTES),
                "total_sin_leer": selector.cantidad_no_leidas(request.user),
            },
        )


class ContadorView(LoginRequiredMixin, View):
    def get(self, request):
        return JsonResponse({"no_leidas": selector.cantidad_no_leidas(request.user)})


class AbrirView(LoginRequiredMixin, View):
    """Marca el aviso como leído y lleva a lo que avisa."""

    def get(self, request, pk):
        notificacion = servicio.obtener(request.user, pk)
        lista = reverse("notificaciones:lista")
        if notificacion is None:
            return redirect(lista)
        servicio.marcar_leida(request.user, pk)
        return redirect(_destino_seguro(request, notificacion.enlace, lista))


class _AccionPost(LoginRequiredMixin, View):
    """Acciones que cambian datos: solo POST, y vuelven a donde estaba la persona."""

    def get(self, request, *args, **kwargs):
        return HttpResponseNotAllowed(["POST"])

    def post(self, request, *args, **kwargs):
        self.ejecutar(request, *args, **kwargs)
        lista = reverse("notificaciones:lista")
        return redirect(_destino_seguro(request, request.POST.get("siguiente"), lista))


class MarcarLeidaView(_AccionPost):
    def ejecutar(self, request, pk):
        servicio.marcar_leida(request.user, pk)


class MarcarTodasView(_AccionPost):
    def ejecutar(self, request):
        servicio.marcar_todas(request.user)


class EliminarView(_AccionPost):
    def ejecutar(self, request, pk):
        servicio.eliminar(request.user, pk)
