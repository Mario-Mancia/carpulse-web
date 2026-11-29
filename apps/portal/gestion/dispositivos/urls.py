from django.urls import path

from apps.portal.gestion.dispositivos import views

urlpatterns = [
    path("dispositivos/", views.ListaView.as_view(), name="dispositivos"),
    path("dispositivos/<int:pk>/", views.DetalleView.as_view(), name="dispositivo_detalle"),
    path("dispositivos/<int:pk>/bloquear/", views.BloquearView.as_view(), name="dispositivo_bloquear"),
    path("dispositivos/<int:pk>/desbloquear/", views.DesbloquearView.as_view(), name="dispositivo_desbloquear"),
    path("dispositivos/<int:pk>/desvincular/", views.DesvincularView.as_view(), name="dispositivo_desvincular"),
    path("dispositivos/<int:pk>/alertas/", views.AlertasView.as_view(), name="dispositivo_alertas"),
    path("lotes/", views.LotesView.as_view(), name="lotes"),
]
