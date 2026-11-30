from django.urls import include, path

from apps.portal.gestion import metricas, tickets, views

app_name = "gestion"

urlpatterns = [
    path("", views.PanelView.as_view(), name="panel"),
    path("metricas/", metricas.MetricasView.as_view(), name="metricas"),
    path("configuracion/", views.ConfiguracionView.as_view(), name="configuracion"),
    # Soporte (Fase 9)
    path("tickets/", tickets.TicketsView.as_view(), name="tickets"),
    path("tickets/<int:pk>/", tickets.TicketDetalleView.as_view(), name="ticket_detalle"),
    path("tickets/<int:pk>/responder/", tickets.TicketResponderView.as_view(), name="ticket_responder"),
    path("tickets/<int:pk>/estado/", tickets.TicketEstadoView.as_view(), name="ticket_estado"),
    path("tickets/<int:pk>/prioridad/", tickets.TicketPrioridadView.as_view(), name="ticket_prioridad"),
    path("tickets/<int:pk>/asignar/", tickets.TicketAsignarView.as_view(), name="ticket_asignar"),
    path("retroalimentacion/", tickets.RetroalimentacionView.as_view(), name="retroalimentacion"),
    path("", include("apps.portal.gestion.dispositivos.urls")),
    path("", include("apps.portal.gestion.cuentas.urls")),
]
