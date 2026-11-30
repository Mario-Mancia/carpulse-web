from apps.core.admin_utils import registrar
from apps.movil.models import TokenMovil

registrar(
    TokenMovil,
    list_display=["id", "usuario", "dispositivo", "creado_en", "ultimo_uso_en", "expira_en", "revocado_en"],
    search_fields=["usuario__correo", "dispositivo"],
    list_filter=["revocado_en"],
    readonly_fields=["huella"],
)
