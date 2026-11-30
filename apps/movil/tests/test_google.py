import hashlib
import time
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.movil.errores import ErrorApi
from apps.movil.servicios import google
from apps.movil.tests.utiles import claims_google

try:
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
except ImportError:  # pragma: no cover
    jwt = None


def con_nonce(nonce="nonce-crudo", **extra):
    return claims_google(nonce=hashlib.sha256(nonce.encode()).hexdigest(), **extra)


class ReglasDelTokenTests(SimpleTestCase):
    def test_token_valido(self):
        claims = con_nonce()
        self.assertEqual(google.validar_claims(claims, "nonce-crudo"), claims)

    def test_el_nonce_debe_coincidir(self):
        with self.assertRaises(ErrorApi) as c:
            google.validar_claims(con_nonce(), "otro-nonce")
        self.assertEqual(c.exception.codigo, "google_invalido")

    def test_el_nonce_es_obligatorio(self):
        with self.assertRaises(ErrorApi):
            google.validar_claims(con_nonce(), "")
        sin_nonce = claims_google()
        with self.assertRaises(ErrorApi):
            google.validar_claims(sin_nonce, "nonce-crudo")

    def test_el_correo_debe_estar_verificado(self):
        with self.assertRaises(ErrorApi) as c:
            google.validar_claims(con_nonce(email_verified=False), "nonce-crudo")
        self.assertEqual(c.exception.codigo, "google_correo_no_verificado")

    def test_el_emisor_debe_ser_google(self):
        with self.assertRaises(ErrorApi):
            google.validar_claims(con_nonce(iss="https://otro.example.com"), "nonce-crudo")

    def test_se_necesita_el_correo_y_el_identificador(self):
        for faltante in ("email", "sub"):
            claims = con_nonce()
            claims.pop(faltante)
            with self.subTest(faltante=faltante), self.assertRaises(ErrorApi):
                google.validar_claims(claims, "nonce-crudo")

    def test_perfil(self):
        self.assertEqual(
            google.perfil_de(claims_google(correo=" Gael@Example.com ")),
            {"correo": "gael@example.com", "nombres": "Gael", "apellidos": "Ríos"},
        )

    def test_solo_se_guardan_los_datos_necesarios(self):
        guardado = google.datos_a_guardar(claims_google(nonce="x", aud="y", hd="z"))
        self.assertNotIn("nonce", guardado)
        self.assertNotIn("aud", guardado)
        self.assertEqual(guardado["sub"], "google-sub-1")


class ConfiguracionTests(SimpleTestCase):
    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=[], SOCIALACCOUNT_PROVIDERS={"google": {}})
    def test_sin_configurar_no_esta_habilitado(self):
        self.assertFalse(google.habilitado())
        with self.assertRaises(ErrorApi) as c:
            google.verificar_id_token("abc", "n")
        self.assertEqual(c.exception.estado, 503)
        self.assertEqual(c.exception.codigo, "google_no_configurado")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=[], SOCIALACCOUNT_PROVIDERS={"google": {"APP": {"client_id": "web-id", "secret": "s"}}})
    def test_usa_el_id_de_cliente_web(self):
        self.assertEqual(google.audiencias(), ["web-id"])

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["movil-id"], SOCIALACCOUNT_PROVIDERS={"google": {"APP": {"client_id": "web-id"}}})
    def test_los_ids_propios_tienen_prioridad(self):
        self.assertEqual(google.audiencias(), ["movil-id"])

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_un_token_ilegible_se_rechaza(self):
        with self.assertLogs("carpulse.movil", "WARNING"):
            with self.assertRaises(ErrorApi) as c:
                google.verificar_id_token("basura", "n")
        self.assertEqual(c.exception.codigo, "google_invalido")

    def test_un_token_no_se_puede_reusar(self):
        from django.core.cache import cache

        cache.clear()
        claims = claims_google()
        google.marcar_usado("token-uno", claims)
        with self.assertRaises(ErrorApi):
            google.marcar_usado("token-uno", claims)
        google.marcar_usado("token-dos", claims)


class FirmaTests(SimpleTestCase):
    def setUp(self):
        if jwt is None:
            self.skipTest("PyJWT con cryptography no está instalado")
        self.clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        llaves = SimpleNamespace(get_signing_key_from_jwt=lambda token: SimpleNamespace(key=self.clave.public_key()))
        parche = patch("apps.movil.servicios.google._llaves", return_value=llaves)
        parche.start()
        self.addCleanup(parche.stop)

    def firmar(self, claims, clave=None):
        return jwt.encode(claims, clave or self.clave, algorithm="RS256")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_token_firmado_y_valido(self):
        claims = con_nonce(aud="web-id")
        datos = google.verificar_id_token(self.firmar(claims), "nonce-crudo")
        self.assertEqual(datos["email"], "gael@example.com")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_audiencia_incorrecta(self):
        with self.assertLogs("carpulse.movil", "WARNING"), self.assertRaises(ErrorApi):
            google.verificar_id_token(self.firmar(con_nonce(aud="otra-app")), "nonce-crudo")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_token_vencido(self):
        claims = con_nonce(aud="web-id", exp=int(time.time()) - 600)
        with self.assertLogs("carpulse.movil", "WARNING"), self.assertRaises(ErrorApi):
            google.verificar_id_token(self.firmar(claims), "nonce-crudo")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_firma_de_otra_llave(self):
        otra = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with self.assertLogs("carpulse.movil", "WARNING"), self.assertRaises(ErrorApi):
            google.verificar_id_token(self.firmar(con_nonce(aud="web-id"), otra), "nonce-crudo")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_nonce_incorrecto(self):
        with self.assertRaises(ErrorApi):
            google.verificar_id_token(self.firmar(con_nonce(aud="web-id")), "nonce-ajeno")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_un_token_sin_firma_no_se_acepta(self):
        sin_firma = jwt.encode(con_nonce(aud="web-id"), key=None, algorithm="none")
        with self.assertLogs("carpulse.movil", "WARNING"), self.assertRaises(ErrorApi):
            google.verificar_id_token(sin_firma, "nonce-crudo")
