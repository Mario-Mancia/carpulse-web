"""Etiquetas de plantilla de la interfaz: panel actual, enlace activo, rol y avisos emergentes."""
from fnmatch import fnmatchcase

from django import forms, template
from django.urls import reverse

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


# ---- Pantallas de acceso (Fase 6.2) ----

ICONOS_ACCESO = {
    "account_login": "login",
    "account_signup": "person_add",
    "account_reset_password": "lock_reset",
    "account_reset_password_done": "mark_email_read",
    "account_reset_password_from_key": "key",
    "account_reset_password_from_key_done": "check_circle",
    "account_email_verification_sent": "mark_email_unread",
    "account_confirm_email": "mark_email_read",
    "account_email": "alternate_email",
    "account_change_password": "password",
    "account_set_password": "password",
    "account_logout": "logout",
    "account_inactive": "block",
    "account_reauthenticate": "verified_user",
    "socialaccount_signup": "person_add",
    "socialaccount_login_error": "error",
    "socialaccount_login_cancelled": "cancel",
    "socialaccount_connections": "link",
}
ICONO_ACCESO_POR_DEFECTO = "shield_person"
CAMPOS_MITAD = {"nombres", "apellidos", "serial", "codigo"}
GRUPOS_REGISTRO = {
    "nombres": ("Tus datos", "badge"),
    "password1": ("Tu contraseña", "lock"),
    "serial": ("Tu tarjeta", "credit_card"),
}


@register.simple_tag(takes_context=True)
def icono_acceso(context):
    """Icono Material de la cabecera de cada pantalla de acceso, según el nombre de la ruta."""
    request = context.get("request")
    resolucion = getattr(request, "resolver_match", None)
    nombre = resolucion.url_name if resolucion else ""
    return ICONOS_ACCESO.get(nombre, ICONO_ACCESO_POR_DEFECTO)


@register.filter
def es_casilla(campo):
    return isinstance(campo.field.widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple))


@register.filter
def es_clave(campo):
    return isinstance(campo.field.widget, forms.PasswordInput)


@register.filter
def clase_campo(campo):
    """Los campos cortos (nombres, serial...) comparten fila en los formularios anchos."""
    return "campo-mitad" if campo.name in CAMPOS_MITAD else ""


@register.filter
def grupo_campo(campo):
    """Título de grupo (texto, icono) que precede a ciertos campos del registro con tarjeta."""
    if "serial" not in campo.form.fields:
        return None
    return GRUPOS_REGISTRO.get(campo.name)


@register.filter
def bs(campo):
    """Dibuja el control con las clases de Bootstrap y marca los errores."""
    widget = campo.field.widget
    if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
        clase = "form-check-input"
    elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
        clase = "form-select"
    else:
        clase = "form-control"
    atributos = {}
    if campo.errors:
        clase += " is-invalid"
        atributos["aria-invalid"] = "true"
    existentes = widget.attrs.get("class", "").split()
    nuevas = [c for c in clase.split() if c not in existentes]
    atributos["class"] = " ".join(existentes + nuevas)
    return campo.as_widget(attrs=atributos)


@register.simple_tag(takes_context=True)
def notificaciones_sin_leer(context):
    """Cuántos avisos sin leer tiene la persona (una sola consulta por petición). 0 si no hay sesión."""
    request = context.get("request")
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return 0
    if not hasattr(request, "_notificaciones_sin_leer"):
        from apps.notificaciones.selectors.notificaciones import cantidad_no_leidas

        request._notificaciones_sin_leer = cantidad_no_leidas(usuario)
    return request._notificaciones_sin_leer


# ---- Accesos del vehículo (Fase 9.5) ----

# (texto, icono, ruta principal, patrones de ruta que la marcan como activa)
SECCIONES_VEHICULO = (
    ("Resumen", "dashboard", "vehiculo_detalle", ("vehiculo_detalle",)),
    ("Métricas", "monitoring", "metricas", ("metricas",)),
    ("Alertas", "notifications", "vehiculo_alertas", ("vehiculo_alertas",)),
    ("Control", "tune", "control", ("control",)),
    ("Servicios", "build", "mantenimientos", ("mantenimientos", "mantenimiento_*")),
    ("Combustible", "local_gas_station", "recargas", ("recargas", "recarga_*")),
    ("Recordatorios", "alarm", "recordatorios", ("recordatorios", "recordatorio_*", "recordatorios_sugeridos")),
    ("Datos", "edit_note", "vehiculo_editar", ("vehiculo_editar",)),
)


@register.inclusion_tag("components/subnav_vehiculo.html", takes_context=True)
def subnav_vehiculo(context):
    """Barra con accesos directos a todas las áreas del vehículo que se está viendo (solo en el módulo del cliente)."""
    request = context.get("request")
    vehiculo = context.get("vehiculo")
    resolucion = getattr(request, "resolver_match", None)
    if (
        resolucion is None
        or resolucion.namespace != "customer"
        or vehiculo is None
        or not getattr(vehiculo, "pk", None)
        or not hasattr(vehiculo, "alias")
        or not hasattr(vehiculo, "cliente_id")
    ):
        return {"mostrar": False}
    actual = resolucion.url_name or ""
    secciones, principal = [], "vehiculo_detalle"
    for texto, icono, ruta, patrones in SECCIONES_VEHICULO:
        activa = any(fnmatchcase(actual, patron) for patron in patrones)
        if activa:
            principal = ruta
        secciones.append(
            {"texto": texto, "icono": icono, "url": reverse(f"customer:{ruta}", args=[vehiculo.pk]), "activa": activa}
        )
    from apps.vehiculos.models import Vehiculo

    otros = Vehiculo.objects.filter(cliente_id=vehiculo.cliente_id, activo=True).exclude(pk=vehiculo.pk).order_by("creado_en", "id")
    return {
        "mostrar": True,
        "vehiculo": vehiculo,
        "secciones": secciones,
        "otros": [{"alias": v.alias, "url": reverse(f"customer:{principal}", args=[v.pk])} for v in otros],
    }
