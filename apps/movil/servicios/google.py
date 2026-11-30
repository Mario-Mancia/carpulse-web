"""Verificación del id_token que entrega "Iniciar sesión con Google" en la app.

La app pide el token con un nonce propio (el servidor recibe el nonce en claro y Google lo firma con su SHA-256).
Aquí se comprueba: firma con las llaves públicas de Google, audiencia (el ID de cliente web), emisor, vigencia,
correo verificado y nonce.
"""
import hashlib
import hmac
import logging
import time

from django.conf import settings
from django.core.cache import cache

from apps.movil.errores import ErrorApi

registro = logging.getLogger("carpulse.movil")

URL_LLAVES = "https://www.googleapis.com/oauth2/v3/certs"
EMISORES = ("https://accounts.google.com", "accounts.google.com")
_cliente_llaves = None


def audiencias():
    """IDs de cliente aceptados: API_MOVIL_GOOGLE_CLIENT_IDS o, si no hay, el ID de cliente web de GOOGLE_CLIENT_ID."""
    propios = [item for item in getattr(settings, "API_MOVIL_GOOGLE_CLIENT_IDS", []) if item]
    if propios:
        return propios
    aplicacion = getattr(settings, "SOCIALACCOUNT_PROVIDERS", {}).get("google", {}).get("APP", {})
    return [aplicacion["client_id"]] if aplicacion.get("client_id") else []


def habilitado():
    return bool(audiencias())


def _llaves():
    global _cliente_llaves
    if _cliente_llaves is None:
        import jwt

        _cliente_llaves = jwt.PyJWKClient(URL_LLAVES, cache_keys=True, lifespan=3600)
    return _cliente_llaves


def _invalido(mensaje="No pudimos verificar tu cuenta de Google. Inténtalo de nuevo."):
    return ErrorApi(401, "google_invalido", mensaje)


def validar_claims(claims, nonce):
    """Reglas que no dependen de la red: emisor, correo verificado y nonce. Lanza ErrorApi si algo no cuadra."""
    if claims.get("iss") not in EMISORES:
        raise _invalido()
    if not claims.get("sub") or not claims.get("email"):
        raise _invalido()
    if claims.get("email_verified") not in (True, "true", "True"):
        raise ErrorApi(401, "google_correo_no_verificado", "Tu cuenta de Google no tiene el correo verificado.")
    esperado = hashlib.sha256((nonce or "").encode("utf-8")).hexdigest()
    recibido = str(claims.get("nonce") or "")
    if not nonce or not hmac.compare_digest(esperado.encode(), recibido.encode()):
        raise _invalido()
    return claims


def verificar_id_token(id_token, nonce):
    """Devuelve los datos (claims) de un id_token de Google válido; si no, lanza ErrorApi."""
    permitidas = audiencias()
    if not permitidas:
        raise ErrorApi(503, "google_no_configurado", "El acceso con Google no está disponible por ahora.")
    try:
        import jwt
    except ImportError:  # pragma: no cover - PyJWT viene con django-allauth[socialaccount]
        registro.error("Falta PyJWT para verificar los tokens de Google.")
        raise ErrorApi(503, "google_no_configurado", "El acceso con Google no está disponible por ahora.")
    if not id_token or len(id_token) > 4096:
        raise _invalido()
    try:
        llave = _llaves().get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            llave.key,
            algorithms=["RS256"],
            audience=permitidas,
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
            leeway=10,
        )
    except jwt.PyJWTError:
        registro.warning("id_token de Google rechazado", exc_info=True)
        raise _invalido()
    return validar_claims(claims, nonce)


def marcar_usado(id_token, claims):
    """Un id_token sirve para abrir una sola sesión: reusarlo (por ejemplo, si alguien lo interceptó) se rechaza."""
    restante = max(int(claims.get("exp") or 0) - int(time.time()), 60)
    huella = hashlib.sha256(id_token.encode("utf-8")).hexdigest()
    if not cache.add(f"movil:google:usado:{huella}", 1, restante):
        raise _invalido()


def perfil_de(claims):
    """Los datos de Google que sirven para precargar el registro."""
    return {
        "correo": (claims.get("email") or "").strip().lower(),
        "nombres": (claims.get("given_name") or "").strip(),
        "apellidos": (claims.get("family_name") or "").strip(),
    }


def datos_a_guardar(claims):
    """Lo mínimo del perfil de Google que se guarda junto a la cuenta vinculada."""
    claves = ("sub", "email", "email_verified", "given_name", "family_name", "name", "picture")
    return {clave: claims[clave] for clave in claves if clave in claims}
