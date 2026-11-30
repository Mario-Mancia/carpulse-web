from django.urls import path

from apps.notificaciones import views

app_name = "notificaciones"

urlpatterns = [
    path("", views.ListaView.as_view(), name="lista"),
    path("recientes/", views.RecientesView.as_view(), name="recientes"),
    path("contador/", views.ContadorView.as_view(), name="contador"),
    path("leer-todas/", views.MarcarTodasView.as_view(), name="marcar_todas"),
    path("<int:pk>/abrir/", views.AbrirView.as_view(), name="abrir"),
    path("<int:pk>/leida/", views.MarcarLeidaView.as_view(), name="marcar_leida"),
    path("<int:pk>/eliminar/", views.EliminarView.as_view(), name="eliminar"),
]
