from django.urls import path

from apps.portal.customer import views

app_name = "customer"

urlpatterns = [
    path("", views.PanelView.as_view(), name="panel"),
    path("dispositivos/agregar/", views.AgregarDispositivoView.as_view(), name="agregar_dispositivo"),
    path("ajustes/", views.AjustesView.as_view(), name="ajustes"),
    path("vehiculos/<int:pk>/", views.VehiculoDetalleView.as_view(), name="vehiculo_detalle"),
    path("vehiculos/<int:pk>/editar/", views.VehiculoEditarView.as_view(), name="vehiculo_editar"),
    path("vehiculos/<int:pk>/alertas/", views.VehiculoAlertasView.as_view(), name="vehiculo_alertas"),
]
