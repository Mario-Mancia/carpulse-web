from django.urls import path

from apps.portal.customer import control, metricas, soporte, views

app_name = "customer"

urlpatterns = [
    path("", views.PanelView.as_view(), name="panel"),
    path("dispositivos/agregar/", views.AgregarDispositivoView.as_view(), name="agregar_dispositivo"),
    path("ajustes/", views.AjustesView.as_view(), name="ajustes"),
    path("vehiculos/<int:pk>/", views.VehiculoDetalleView.as_view(), name="vehiculo_detalle"),
    path("vehiculos/<int:pk>/editar/", views.VehiculoEditarView.as_view(), name="vehiculo_editar"),
    path("vehiculos/<int:pk>/alertas/", views.VehiculoAlertasView.as_view(), name="vehiculo_alertas"),
    path("vehiculos/<int:pk>/metricas/", metricas.MetricasView.as_view(), name="metricas"),
    # Soporte (Fase 9)
    path("soporte/", soporte.SoporteView.as_view(), name="soporte"),
    path("soporte/nuevo/", soporte.TicketNuevoView.as_view(), name="ticket_nuevo"),
    path("soporte/<int:pk>/", soporte.TicketDetalleView.as_view(), name="ticket_detalle"),
    path("soporte/<int:pk>/responder/", soporte.TicketResponderView.as_view(), name="ticket_responder"),
    path("soporte/<int:pk>/cerrar/", soporte.TicketCerrarView.as_view(), name="ticket_cerrar"),
    path("soporte/<int:pk>/calificar/", soporte.TicketCalificarView.as_view(), name="ticket_calificar"),
    # Control del vehículo (Fase 5)
    path("vehiculos/<int:pk>/control/", control.ControlView.as_view(), name="control"),
    path("vehiculos/<int:pk>/control/servicios/", control.MantenimientosView.as_view(), name="mantenimientos"),
    path("vehiculos/<int:pk>/control/servicios/nuevo/", control.MantenimientoFormularioView.as_view(), name="mantenimiento_nuevo"),
    path("vehiculos/<int:pk>/control/servicios/<int:reg>/editar/", control.MantenimientoFormularioView.as_view(), name="mantenimiento_editar"),
    path("vehiculos/<int:pk>/control/servicios/<int:reg>/eliminar/", control.MantenimientoEliminarView.as_view(), name="mantenimiento_eliminar"),
    path("vehiculos/<int:pk>/control/recargas/", control.RecargasView.as_view(), name="recargas"),
    path("vehiculos/<int:pk>/control/recargas/nueva/", control.RecargaFormularioView.as_view(), name="recarga_nueva"),
    path("vehiculos/<int:pk>/control/recargas/<int:reg>/editar/", control.RecargaFormularioView.as_view(), name="recarga_editar"),
    path("vehiculos/<int:pk>/control/recargas/<int:reg>/eliminar/", control.RecargaEliminarView.as_view(), name="recarga_eliminar"),
    path("vehiculos/<int:pk>/control/recordatorios/", control.RecordatoriosView.as_view(), name="recordatorios"),
    path("vehiculos/<int:pk>/control/recordatorios/nuevo/", control.RecordatorioFormularioView.as_view(), name="recordatorio_nuevo"),
    path("vehiculos/<int:pk>/control/recordatorios/sugeridos/", control.RecordatoriosSugeridosView.as_view(), name="recordatorios_sugeridos"),
    path("vehiculos/<int:pk>/control/recordatorios/<int:reg>/editar/", control.RecordatorioFormularioView.as_view(), name="recordatorio_editar"),
    path("vehiculos/<int:pk>/control/recordatorios/<int:reg>/eliminar/", control.RecordatorioEliminarView.as_view(), name="recordatorio_eliminar"),
]
