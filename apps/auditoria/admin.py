from django.contrib import admin

from apps.auditoria.models import Registro


@admin.register(Registro)
class RegistroAdmin(admin.ModelAdmin):
    list_display = ("creado_en", "actor_correo", "accion", "objeto_tipo", "objeto_texto")
    list_filter = ("accion", "objeto_tipo")
    search_fields = ("actor_correo", "objeto_texto", "detalle")
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
