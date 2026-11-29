from django.contrib import admin

from apps.telemetria.models import Alerta, Sincronizacion


class SoloLecturaAdmin(admin.ModelAdmin):
    list_per_page = 50
    list_select_related = True

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Sincronizacion)
class SincronizacionAdmin(SoloLecturaAdmin):
    list_display = ("dispositivo", "recibida_en", "eventos_recibidos", "eventos_nuevos", "eventos_duplicados", "eventos_descartados")
    search_fields = ("dispositivo__serial",)


@admin.register(Alerta)
class AlertaAdmin(SoloLecturaAdmin):
    list_display = ("dispositivo", "tipo", "severidad", "codigo", "ocurrida_en", "hora_exacta")
    list_filter = ("tipo", "severidad")
    search_fields = ("dispositivo__serial", "codigo")
