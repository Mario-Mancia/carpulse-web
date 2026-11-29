"""Generación y verificación de tarjetas (serial + código)."""
import hashlib
import hmac
import re
import secrets

from django.conf import settings

# Sin 0/O/1/I/L para que no se confundan al escribir el código de la tarjeta.
ALFABETO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
PREFIJO_SERIAL = "CP"


def _aleatorio(largo):
    return "".join(secrets.choice(ALFABETO) for _ in range(largo))


def generar_serial(prefijo=PREFIJO_SERIAL):
    return f"{prefijo}-{_aleatorio(8)}"


def generar_codigo():
    return "-".join(_aleatorio(4) for _ in range(3))


def normalizar_codigo(codigo):
    """Quita guiones y espacios y pasa a mayúsculas: 'abcd efgh-jklm' == 'ABCDEFGHJKLM'."""
    return re.sub(r"[^A-Za-z0-9]", "", str(codigo or "")).upper()


def normalizar_serial(serial):
    return str(serial or "").strip().upper()


def _clave():
    clave = getattr(settings, "CODIGO_TARJETA_CLAVE", None) or settings.SECRET_KEY
    return str(clave).encode()


def hash_codigo(codigo):
    mensaje = b"carpulse-tarjeta:" + normalizar_codigo(codigo).encode()
    return hmac.new(_clave(), mensaje, hashlib.sha256).hexdigest()


def codigos_coinciden(hash_guardado, codigo):
    return hmac.compare_digest(str(hash_guardado), hash_codigo(codigo))
