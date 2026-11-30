from unittest.mock import patch

from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from allauth.socialaccount.models import SocialAccount
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from apps.clientes.models import Cliente
from apps.dispositivos.models import Dispositivo, TipoEvento
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.movil.models import TokenMovil
from apps.movil.tests.utiles import ApiTestCase, claims_google
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_PENDIENTE, GRUPO_CLIENTE
from apps.usuarios.models import Usuario
from apps.usuarios.tests.utiles import CLAVE, crear_cliente, crear_operador


class RegistroConCorreoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, tarjetas = crear_tarjetas(2)
        self.serial, self.codigo = tarjetas[0]
        self.otro_serial, self.otro_codigo = tarjetas[1]

    def datos(self, **cambios):
        datos = {
            "correo": "nuevo@example.com",
            "password": CLAVE,
            "nombres": "Nora",
            "apellidos": "Díaz",
            "telefono": "",
            "serial": self.serial,
            "codigo": self.codigo,
        }
        datos.update(cambios)
        return datos

    def test_registro_completo(self):
        r = self.POST("auth/registro/", self.datos())
        self.assertEqual(r.status_code, 201, r.content)
        cuerpo = r.json()
        self.assertTrue(cuerpo["requiere_confirmacion"])
        self.assertEqual(cuerpo["correo"], "nuevo@example.com")
        self.assertNotIn("token", cuerpo)
        usuario = Usuario.objects.get(correo="nuevo@example.com")
        self.assertEqual(usuario.estado_id, ESTADO_PENDIENTE)
        self.assertFalse(usuario.is_staff)
        self.assertTrue(usuario.groups.filter(name=GRUPO_CLIENTE).exists())
        self.assertEqual(usuario.cliente.nombres, "Nora")
        dispositivo = Dispositivo.objects.get(serial=self.serial)
        self.assertEqual(dispositivo.cliente, usuario.cliente)
        self.assertTrue(dispositivo.eventos.filter(tipo=TipoEvento.VINCULADO).exists())
        self.assertEqual(dispositivo.vehiculo.cliente, usuario.cliente)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["nuevo@example.com"])
        self.assertEqual(TokenMovil.objects.count(), 0)

    def test_hay_que_confirmar_el_correo_antes_de_entrar(self):
        self.POST("auth/registro/", self.datos())
        r = self.POST("auth/login/", {"correo": "nuevo@example.com", "password": CLAVE})
        self.assertError(r, 403, "correo_no_confirmado")
        usuario = Usuario.objects.get(correo="nuevo@example.com")
        direccion = EmailAddress.objects.get(user=usuario, email="nuevo@example.com")
        self.client.post(reverse("account_confirm_email", args=[EmailConfirmationHMAC(direccion).key]))
        usuario.refresh_from_db()
        self.assertEqual(usuario.estado_id, ESTADO_ACTIVO)
        r = self.POST("auth/login/", {"correo": "nuevo@example.com", "password": CLAVE})
        self.assertEqual(r.status_code, 200)

    def test_reenviar_la_confirmacion(self):
        self.POST("auth/registro/", self.datos())
        r = self.POST("auth/reenviar-confirmacion/", {"correo": "nuevo@example.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)

    def test_reenviar_no_revela_si_el_correo_existe(self):
        r = self.POST("auth/reenviar-confirmacion/", {"correo": "nadie@example.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(r.json(), self.POST("auth/reenviar-confirmacion/", {"correo": "otro@example.com"}).json())

    def test_reenviar_no_manda_nada_a_una_cuenta_ya_confirmada(self):
        crear_cliente("ya@example.com")
        self.POST("auth/reenviar-confirmacion/", {"correo": "ya@example.com"})
        self.assertEqual(len(mail.outbox), 0)

    def test_reenviar_tiene_limite(self):
        for _ in range(3):
            self.assertEqual(self.POST("auth/reenviar-confirmacion/", {"correo": "x@example.com"}).status_code, 200)
        self.assertError(self.POST("auth/reenviar-confirmacion/", {"correo": "x@example.com"}), 429, "demasiados_intentos")

    def test_codigo_incorrecto(self):
        r = self.POST("auth/registro/", self.datos(codigo="AAAA-AAAA-AAAA"))
        self.assertError(r, 400, "datos_invalidos")
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)

    def test_codigo_de_otra_tarjeta(self):
        r = self.POST("auth/registro/", self.datos(codigo=self.otro_codigo))
        self.assertError(r, 400, "datos_invalidos")
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_sin_tarjeta(self):
        r = self.POST("auth/registro/", self.datos(serial="", codigo=""))
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("serial", error["campos"])
        self.assertIn("codigo", error["campos"])

    def test_la_tarjeta_es_de_un_solo_uso(self):
        self.POST("auth/registro/", self.datos())
        r = self.POST("auth/registro/", self.datos(correo="segundo@example.com"))
        self.assertError(r, 400, "datos_invalidos")
        self.assertFalse(Usuario.objects.filter(correo="segundo@example.com").exists())

    def test_correo_repetido(self):
        crear_cliente("nuevo@example.com")
        error = self.assertError(self.POST("auth/registro/", self.datos()), 400, "datos_invalidos")
        self.assertIn("correo", error["campos"])
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)

    def test_correo_repetido_con_otras_mayusculas(self):
        crear_cliente("nuevo@example.com")
        error = self.assertError(self.POST("auth/registro/", self.datos(correo="NUEVO@example.com")), 400, "datos_invalidos")
        self.assertIn("correo", error["campos"])

    def test_contrasena_debil(self):
        error = self.assertError(self.POST("auth/registro/", self.datos(password="12345678")), 400, "datos_invalidos")
        self.assertIn("password", error["campos"])

    def test_nombres_invalidos(self):
        error = self.assertError(self.POST("auth/registro/", self.datos(nombres="N0ra<>")), 400, "datos_invalidos")
        self.assertIn("nombres", error["campos"])

    def test_se_frena_el_adivinar_codigos(self):
        for _ in range(10):
            self.assertEqual(self.POST("auth/registro/", self.datos(codigo="AAAA-AAAA-AAAA")).status_code, 400)
        r = self.POST("auth/registro/", self.datos())
        self.assertError(r, 429, "demasiados_intentos")
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)

    def test_si_falla_el_correo_no_queda_nada_a_medias(self):
        with patch("allauth.account.models.EmailAddress.send_confirmation", side_effect=RuntimeError("smtp")):
            r = self.POST("auth/registro/", self.datos())
        self.assertError(r, 503, "correo_no_disponible")
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())
        self.assertFalse(Cliente.objects.filter(correo="nuevo@example.com").exists())
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)
        r = self.POST("auth/registro/", self.datos())
        self.assertEqual(r.status_code, 201)


class RecuperarContrasenaTests(ApiTestCase):
    def test_manda_el_enlace(self):
        crear_cliente("carla@example.com")
        r = self.POST("auth/recuperar/", {"correo": "carla@example.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["carla@example.com"])

    def test_la_respuesta_es_la_misma_exista_o_no(self):
        crear_cliente("carla@example.com")
        a = self.POST("auth/recuperar/", {"correo": "carla@example.com"})
        b = self.POST("auth/recuperar/", {"correo": "nadie@example.com"})
        self.assertEqual(a.status_code, b.status_code)
        self.assertEqual(a.json(), b.json())

    def test_correo_con_formato_invalido(self):
        error = self.assertError(self.POST("auth/recuperar/", {"correo": "no-es-correo"}), 400, "datos_invalidos")
        self.assertIn("correo", error["campos"])

    def test_tiene_limite(self):
        crear_cliente("carla@example.com")
        for _ in range(3):
            self.assertEqual(self.POST("auth/recuperar/", {"correo": "carla@example.com"}).status_code, 200)
        self.assertError(self.POST("auth/recuperar/", {"correo": "carla@example.com"}), 429, "demasiados_intentos")


class GoogleFlujoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        _, tarjetas = crear_tarjetas(2)
        self.serial, self.codigo = tarjetas[0]

    def con(self, claims):
        """Hace que el servidor 'vea' este token de Google (la firma se prueba en test_google)."""
        parche = patch("apps.movil.servicios.google.verificar_id_token", return_value=claims)
        parche.start()
        self.addCleanup(parche.stop)

    def registro(self, **cambios):
        datos = {"id_token": "token-1", "nonce": "n", "serial": self.serial, "codigo": self.codigo}
        datos.update(cambios)
        return self.POST("auth/registro/", datos)

    def test_registro_con_google(self):
        self.con(claims_google())
        r = self.registro()
        self.assertEqual(r.status_code, 201, r.content)
        cuerpo = r.json()
        self.assertTrue(cuerpo["token"].startswith("cpm_"))
        self.assertFalse(cuerpo["requiere_confirmacion"])
        self.assertEqual(cuerpo["usuario"]["correo"], "gael@example.com")
        self.assertEqual(cuerpo["usuario"]["nombres"], "Gael")
        self.assertEqual(cuerpo["usuario"]["apellidos"], "Ríos")
        usuario = Usuario.objects.get(correo="gael@example.com")
        self.assertEqual(usuario.estado_id, ESTADO_ACTIVO)
        self.assertFalse(usuario.has_usable_password())
        self.assertTrue(usuario.groups.filter(name=GRUPO_CLIENTE).exists())
        self.assertTrue(EmailAddress.objects.get(user=usuario).verified)
        self.assertTrue(SocialAccount.objects.filter(user=usuario, provider="google", uid="google-sub-1").exists())
        self.assertEqual(Dispositivo.objects.get(serial=self.serial).cliente, usuario.cliente)
        self.assertEqual(len(mail.outbox), 0)

    def test_se_pueden_corregir_los_nombres(self):
        self.con(claims_google())
        r = self.registro(nombres="Gabriel", apellidos="Ríos Mena", telefono="7000-0000")
        self.assertEqual(r.status_code, 201, r.content)
        usuario = Usuario.objects.get(correo="gael@example.com")
        self.assertEqual(usuario.nombres, "Gabriel")
        self.assertEqual(usuario.telefono, "7000-0000")

    def test_registro_con_google_pide_la_tarjeta(self):
        self.con(claims_google())
        r = self.registro(codigo="AAAA-AAAA-AAAA")
        self.assertError(r, 400, "datos_invalidos")
        self.assertFalse(Usuario.objects.filter(correo="gael@example.com").exists())
        # El token de Google no se gastó: con la tarjeta correcta sirve.
        self.assertEqual(self.registro().status_code, 201)

    def test_registro_con_google_si_el_correo_ya_existe(self):
        crear_cliente("gael@example.com")
        self.con(claims_google())
        self.assertError(self.registro(), 409, "cuenta_existente")
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)

    def test_entrar_con_una_cuenta_de_google_registrada(self):
        self.con(claims_google())
        self.registro()
        r = self.POST("auth/google/", {"id_token": "token-2", "nonce": "n2"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["usuario"]["correo"], "gael@example.com")

    def test_un_token_de_google_no_se_puede_reusar(self):
        self.con(claims_google())
        self.registro()
        r = self.POST("auth/google/", {"id_token": "token-1", "nonce": "n"})
        self.assertError(r, 401, "google_invalido")

    def test_google_sin_cuenta_pide_registrarse(self):
        self.con(claims_google())
        r = self.POST("auth/google/", {"id_token": "token-3", "nonce": "n"})
        error = self.assertError(r, 404, "registro_requerido")
        self.assertEqual(r.json()["error"]["datos"]["perfil"]["correo"], "gael@example.com")
        self.assertEqual(r.json()["error"]["datos"]["perfil"]["nombres"], "Gael")
        self.assertEqual(error["campos"], {})
        self.assertEqual(TokenMovil.objects.count(), 0)
        self.assertFalse(Usuario.objects.filter(correo="gael@example.com").exists())

    def test_google_vincula_una_cuenta_de_correo_ya_confirmada(self):
        usuario = crear_cliente("gael@example.com")
        self.con(claims_google())
        r = self.POST("auth/google/", {"id_token": "token-4", "nonce": "n"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["usuario"]["id"], usuario.pk)
        self.assertTrue(SocialAccount.objects.filter(user=usuario, provider="google").exists())

    def test_google_no_vincula_cuentas_sin_confirmar(self):
        crear_cliente("gael@example.com", estado_id=ESTADO_PENDIENTE)
        self.con(claims_google())
        r = self.POST("auth/google/", {"id_token": "token-5", "nonce": "n"})
        self.assertError(r, 403, "correo_no_confirmado")
        self.assertFalse(SocialAccount.objects.exists())

    def test_google_no_deja_entrar_al_equipo(self):
        operador = crear_operador("gael@example.com")
        self.con(claims_google())
        r = self.POST("auth/google/", {"id_token": "token-6", "nonce": "n"})
        self.assertError(r, 403, "rol_no_permitido")
        self.assertFalse(SocialAccount.objects.filter(user=operador).exists())
        self.assertEqual(TokenMovil.objects.count(), 0)

    def test_google_no_deja_entrar_al_equipo_aunque_ya_este_vinculada(self):
        operador = crear_operador("gael@example.com")
        SocialAccount.objects.create(user=operador, provider="google", uid="google-sub-1", extra_data={})
        self.con(claims_google())
        r = self.POST("auth/google/", {"id_token": "token-7", "nonce": "n"})
        self.assertError(r, 403, "rol_no_permitido")

    def test_una_cuenta_creada_en_la_web_con_google_tambien_entra(self):
        usuario = crear_cliente("gael@example.com")
        SocialAccount.objects.create(user=usuario, provider="google", uid="google-sub-1", extra_data={})
        self.con(claims_google(correo="otro-correo@example.com"))
        r = self.POST("auth/google/", {"id_token": "token-8", "nonce": "n"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["usuario"]["id"], usuario.pk)

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=["web-id"])
    def test_un_token_de_google_invalido_se_rechaza(self):
        with self.assertLogs("carpulse.movil", "WARNING"):
            r = self.POST("auth/google/", {"id_token": "basura", "nonce": "n"})
        self.assertError(r, 401, "google_invalido")

    @override_settings(API_MOVIL_GOOGLE_CLIENT_IDS=[], SOCIALACCOUNT_PROVIDERS={"google": {}})
    def test_sin_configurar_google_responde_503(self):
        r = self.POST("auth/google/", {"id_token": "basura", "nonce": "n"})
        self.assertError(r, 503, "google_no_configurado")

    def test_faltan_datos(self):
        error = self.assertError(self.POST("auth/google/", {}), 400, "datos_invalidos")
        self.assertIn("id_token", error["campos"])
        self.assertIn("nonce", error["campos"])
