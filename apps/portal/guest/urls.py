from django.urls import path

from apps.portal.guest import views

app_name = "guest"

urlpatterns = [
    path("", views.InicioView.as_view(), name="inicio"),
    path("manual/", views.ManualView.as_view(), name="manual"),
    path("contacto/", views.ContactoView.as_view(), name="contacto"),
    path("terminos/", views.TerminosView.as_view(), name="terminos"),
]
