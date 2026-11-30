"""Etiquetas de plantilla de la interfaz: panel actual, enlace activo, rol y avisos emergentes."""
from fnmatch import fnmatchcase

from django import template

register = template.Library()

PANELES = ("customer", "gestion")

TIPO_TOAST = {"debug": "info", "info": "info", "success": "success", "warning": "warning", "error": "error"}
ICONO_TOAST = {"success": "check_circle", "error": "error", "warning": "warning", "info": "info"}
TITULO_TOAST = {"success": "Listo", "error": "Error", "warning": "Atención", "info": "Información"}


@register.simple_tag(takes_context=True)
def panel_actual(context):
    """Devuelve "customer", "gestion" o "guest": decide qué menú muestra la barra.

    - En las páginas públicas (guest), siempre el menú público, aunque haya sesión.
    - Con sesión en el resto de rutas (módulos, cuenta de allauth, errores), el módulo propio del usuario:
      así una página 403 no le muestra a un operador el menú del cliente.
    - Sin sesión, el módulo de la ruta (que enviará a iniciar sesión) o guest.
    """
    request = context.get("request")
    if request is None:
        return "guest"
    resolucion = getattr(request, "resolver_match", None)
    espacio = resolucion.namespace if resolucion else ""
    if espacio == "guest":
        return "guest"
    usuario = getattr(request, "user", None)
    if usuario is not None and usuario.is_authenticated:
        return "gestion" if usuario.es_personal else "customer"
    return espacio if espacio in PANELES else "guest"


@register.simple_tag(takes_context=True)
def activo(context, *patrones):
    """Devuelve "active" si la ruta actual (espacio:nombre) coincide con algún patrón (admite *)."""
    request = context.get("request")
    resolucion = getattr(request, "resolver_match", None)
    if resolucion is None or not resolucion.url_name:
        return ""
    nombre = f"{resolucion.namespace}:{resolucion.url_name}" if resolucion.namespace else resolucion.url_name
    return "active" if any(fnmatchcase(nombre, patron) for patron in patrones) else ""


@register.simple_tag(takes_context=True)
def es_rol(context, *roles):
    """True si el usuario de la sesión tiene alguno de los roles (comprobación estricta del modelo)."""
    usuario = context.get("user")
    if usuario is None:
        usuario = getattr(context.get("request"), "user", None)
    return bool(usuario is not None and usuario.is_authenticated and usuario.tiene_algun_rol(roles))


@register.filter
def tipo_toast(nivel):
    return TIPO_TOAST.get(str(nivel), "info")


@register.filter
def icono_toast(nivel):
    return ICONO_TOAST[tipo_toast(nivel)]


@register.filter
def titulo_toast(nivel):
    return TITULO_TOAST[tipo_toast(nivel)]


@register.filter
def inicial(valor):
    """Primera letra en mayúscula (para el avatar)."""
    texto = str(valor or "").strip()
    return texto[:1].upper()
