"""Freno a los intentos con credenciales incorrectas (por IP), para que nadie adivine códigos."""
from django.conf import settings
from django.core.cache import cache


def _maximo():
    return getattr(settings, "API_SYNC_MAX_FALLOS", 10)


def _ventana():
    return getattr(settings, "API_SYNC_VENTANA_FALLOS", 300)


def _clave(ip):
    return f"api_sync_fallos:{ip or 'desconocida'}"


def excedido(ip):
    return cache.get(_clave(ip), 0) >= _maximo()


def registrar_fallo(ip):
    clave = _clave(ip)
    if cache.add(clave, 1, _ventana()):
        return 1
    try:
        return cache.incr(clave)
    except ValueError:
        cache.set(clave, 1, _ventana())
        return 1


def espera_segundos():
    return _ventana()
