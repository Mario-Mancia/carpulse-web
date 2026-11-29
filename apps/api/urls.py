from django.urls import path

from apps.api import views

app_name = "api"

urlpatterns = [
    path("v1/device/sync/", views.SincronizarView.as_view(), name="sincronizar"),
]
