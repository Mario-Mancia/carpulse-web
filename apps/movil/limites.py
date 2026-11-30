"""Frenos a los intentos repetidos (por IP, por correo...), guardados en la caché del servidor."""
import ipaddress

from django.conf import settings
from django.core.cache import cache

from apps.movil.errores import ErrorApi

MENSAJE_LIMITE = "Demasiados intentos. Espera un momento e inténtalo de nuevo."


def ip_de(request):
    """La IP de quien llama. Detrás del proxy local (127.0.0.1) se usa la que él reenvía."""
    ip = request.META.get("REMOTE_ADDR") or ""
    if ip in ("127.0.0.1", "::1"):
        reenviada = (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
        if reenviada:
            ip = reenviada
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def _clave(nombre, identificador):
    return f"movil:{nombre}:{identificador or 'desconocido'}"


def _sumar(clave, ventana):
    if cache.add(clave, 1, ventana):
        return 1
    try:
        return cache.incr(clave)
    except ValueError:  # la clave venció entre add e incr
        cache.set(clave, 1, ventana)
        return 1


def consumir(nombre, identificador, maximo, ventana):
    """Cuenta un intento y lanza 429 si ya pasó del máximo dentro de la ventana (segundos)."""
    if _sumar(_clave(nombre, identificador), ventana) > maximo:
        raise ErrorApi(429, "demasiados_intentos", MENSAJE_LIMITE, cabeceras={"Retry-After": str(ventana)})


def bloqueado(nombre, identificador, maximo):
    return cache.get(_clave(nombre, identificador), 0) >= maximo


def fallo(nombre, identificador, ventana):
    return _sumar(_clave(nombre, identificador), ventana)


def limpiar(nombre, identificador):
    cache.delete(_clave(nombre, identificador))


def bloqueo_de_acceso():
    """(fallos permitidos, segundos de espera): los mismos valores que usa el acceso web (django-axes)."""
    maximo = getattr(settings, "AXES_FAILURE_LIMIT", 5)
    espera = getattr(settings, "AXES_COOLOFF_TIME", None)
    segundos = int(espera.total_seconds()) if hasattr(espera, "total_seconds") else 1800
    return maximo, segundos


# Intentos con una tarjeta incorrecta (registro y "agregar dispositivo"): igual que el dispositivo, por IP.
TARJETA_MAXIMO = 10
TARJETA_VENTANA = 600


def exigir_tarjeta_libre(request):
    if bloqueado("tarjeta", ip_de(request), TARJETA_MAXIMO):
        raise ErrorApi(
            429, "demasiados_intentos", "Demasiados intentos con la tarjeta. Espera unos minutos.",
            cabeceras={"Retry-After": str(TARJETA_VENTANA)},
        )


def registrar_fallo_de_tarjeta(request):
    fallo("tarjeta", ip_de(request), TARJETA_VENTANA)
