"""Notificaciones del cliente: lista, contador y acciones (leer, leer todas, eliminar)."""
from apps.movil import errores
from apps.movil.base import VistaApi
from apps.movil.respuestas import pagina_de, responder
from apps.movil.serializadores import notificacion_de
from apps.notificaciones.selectors import notificaciones as selector
from apps.notificaciones.services import avisos, notificaciones as servicio, recordatorios

POR_PAGINA = 20


class NotificacionesView(VistaApi):
    def get(self, request):
        # Igual que en la web: al abrir los avisos se ponen al día los recordatorios (a lo sumo cada 15 minutos).
        avisos.intentar(recordatorios.revisar_si_toca, request.cliente)
        solo_sin_leer = request.GET.get("filtro") == "sin_leer"
        consulta = selector.no_leidas(request.usuario) if solo_sin_leer else selector.de_usuario(request.usuario)
        datos = pagina_de(request, consulta, notificacion_de, por_pagina=POR_PAGINA)
        datos["filtro"] = "sin_leer" if solo_sin_leer else "todas"
        datos["no_leidas"] = selector.cantidad_no_leidas(request.usuario)
        return responder(datos)


class ContadorView(VistaApi):
    def get(self, request):
        return responder({"no_leidas": selector.cantidad_no_leidas(request.usuario)})


class MarcarLeidaView(VistaApi):
    def post(self, request, pk):
        if not servicio.marcar_leida(request.usuario, pk):
            raise errores.no_encontrado("No encontramos ese aviso.")
        return responder({"ok": True, "no_leidas": selector.cantidad_no_leidas(request.usuario)})


class MarcarTodasView(VistaApi):
    def post(self, request):
        marcadas = servicio.marcar_todas(request.usuario)
        return responder({"ok": True, "marcadas": marcadas, "no_leidas": 0})


class EliminarView(VistaApi):
    """DELETE o POST (la app móvil no siempre puede enviar DELETE)."""

    def delete(self, request, pk):
        if not servicio.eliminar(request.usuario, pk):
            raise errores.no_encontrado("No encontramos ese aviso.")
        return responder({"ok": True, "no_leidas": selector.cantidad_no_leidas(request.usuario)})

    def post(self, request, pk):
        return self.delete(request, pk)
