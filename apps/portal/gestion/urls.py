from django.urls import include, path

from apps.portal.gestion import metricas, views

app_name = "gestion"

urlpatterns = [
    path("", views.PanelView.as_view(), name="panel"),
    path("metricas/", metricas.MetricasView.as_view(), name="metricas"),
    path("configuracion/", views.ConfiguracionView.as_view(), name="configuracion"),
    path("", include("apps.portal.gestion.dispositivos.urls")),
    path("", include("apps.portal.gestion.cuentas.urls")),
]
