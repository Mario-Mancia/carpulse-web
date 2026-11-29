from django.urls import path

from apps.portal.gestion.cuentas import views

urlpatterns = [
    path("empleados/", views.EmpleadosView.as_view(), name="empleados"),
    path("empleados/nuevo/", views.EmpleadoNuevoView.as_view(), name="empleado_nuevo"),
    path("empleados/<int:pk>/", views.EmpleadoDetalleView.as_view(), name="empleado_detalle"),
    path("empleados/<int:pk>/clave/", views.EmpleadoClaveView.as_view(), name="empleado_clave"),
    path("clientes/", views.ClientesView.as_view(), name="clientes"),
    path("clientes/<int:pk>/", views.ClienteDetalleView.as_view(), name="cliente_detalle"),
    path("clientes/<int:pk>/suspender/", views.ClienteSuspenderView.as_view(), name="cliente_suspender"),
    path("clientes/<int:pk>/reactivar/", views.ClienteReactivarView.as_view(), name="cliente_reactivar"),
    path("auditoria/", views.AuditoriaView.as_view(), name="auditoria"),
]
