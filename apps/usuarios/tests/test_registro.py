from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.clientes.models import Cliente
from apps.dispositivos.models import Dispositivo, TipoEvento
from apps.dispositivos.services import dispositivos as servicio
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_PENDIENTE, GRUPO_CLIENTE
from apps.usuarios.forms.registro import RegistroSocialForm
from apps.usuarios.models import Usuario
from apps.usuarios.tests.utiles import CLAVE, crear_operador


class RegistroConTarjetaTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(2)
        self.serial, self.codigo = tarjetas[0]
        self.otro_serial, self.otro_codigo = tarjetas[1]
        self.url = reverse("account_signup")

    def datos(self, **cambios):
        datos = {
            "email": "nuevo@example.com",
            "password1": CLAVE,
            "password2": CLAVE,
            "nombres": "Nora",
            "apellidos": "Díaz",
            "telefono": "",
            "serial": self.serial,
            "codigo": self.codigo,
        }
        datos.update(cambios)
        return datos

    def test_el_formulario_pide_la_tarjeta(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        for campo in ("nombres", "apellidos", "serial", "codigo"):
            self.assertContains(respuesta, f'name="{campo}"')

    def test_registro_completo(self):
        respuesta = self.client.post(self.url, self.datos())
        self.assertRedirects(respuesta, reverse("account_email_verification_sent"), fetch_redirect_response=False)
        usuario = Usuario.objects.get(correo="nuevo@example.com")
        self.assertEqual(usuario.estado_id, ESTADO_PENDIENTE)
        self.assertFalse(usuario.is_staff)
        self.assertTrue(usuario.groups.filter(name=GRUPO_CLIENTE).exists())
        self.assertEqual(usuario.cliente.nombres, "Nora")
        dispositivo = Dispositivo.objects.get(serial=self.serial)
        self.assertEqual(dispositivo.cliente, usuario.cliente)
        self.assertTrue(dispositivo.eventos.filter(tipo=TipoEvento.VINCULADO).exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_codigo_incorrecto(self):
        respuesta = self.client.post(self.url, self.datos(codigo="AAAA-AAAA-AAAA"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "no es válida")
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)

    def test_codigo_de_otra_tarjeta(self):
        respuesta = self.client.post(self.url, self.datos(codigo=self.otro_codigo))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_sin_tarjeta(self):
        respuesta = self.client.post(self.url, self.datos(serial="", codigo=""))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_tarjeta_de_un_solo_uso(self):
        self.client.post(self.url, self.datos())
        respuesta = self.client.post(self.url, self.datos(email="segundo@example.com"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "no es válida")
        self.assertFalse(Usuario.objects.filter(correo="segundo@example.com").exists())

    def test_tarjeta_bloqueada(self):
        servicio.bloquear(Dispositivo.objects.get(serial=self.serial).pk, crear_operador(), "Prueba")
        respuesta = self.client.post(self.url, self.datos())
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_serial_y_codigo_se_aceptan_en_minusculas_y_sin_guiones(self):
        respuesta = self.client.post(
            self.url, self.datos(serial=self.serial.lower(), codigo=self.codigo.lower().replace("-", " "))
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_datos_personales_invalidos(self):
        for campo, valor in (("nombres", "Ana3"), ("apellidos", ""), ("telefono", "abc")):
            respuesta = self.client.post(self.url, self.datos(**{campo: valor}))
            self.assertEqual(respuesta.status_code, 200, campo)
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_claves_distintas(self):
        respuesta = self.client.post(self.url, self.datos(password2="otra-clave-distinta-1"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())
        self.assertIsNone(Dispositivo.objects.get(serial=self.serial).cliente)


class ConfirmacionDeCorreoTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]
        self.client.post(
            reverse("account_signup"),
            {
                "email": "nuevo@example.com", "password1": CLAVE, "password2": CLAVE, "nombres": "Nora",
                "apellidos": "Díaz", "telefono": "", "serial": self.serial, "codigo": self.codigo,
            },
        )
        self.usuario = Usuario.objects.get(correo="nuevo@example.com")

    def test_no_puede_entrar_sin_confirmar(self):
        self.client.post(reverse("account_login"), {"login": "nuevo@example.com", "password": CLAVE})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_confirmar_activa_la_cuenta_y_permite_entrar(self):
        direccion = EmailAddress.objects.get(user=self.usuario, email="nuevo@example.com")
        clave = EmailConfirmationHMAC(direccion).key
        self.client.post(reverse("account_confirm_email", args=[clave]))
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.estado_id, ESTADO_ACTIVO)
        direccion.refresh_from_db()
        self.assertTrue(direccion.verified)
        respuesta = self.client.post(reverse("account_login"), {"login": "nuevo@example.com", "password": CLAVE})
        self.assertRedirects(respuesta, reverse("redirigir"), fetch_redirect_response=False)
        self.assertRedirects(self.client.get(reverse("redirigir")), reverse("customer:panel"), fetch_redirect_response=False)


class RegistroSocialTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]

    def sociallogin(self):
        usuario = Usuario(correo="google@example.com", nombres="", apellidos="")
        cuenta = SocialAccount(
            provider="google",
            uid="1234567890",
            extra_data={"given_name": "Gina", "family_name": "Soto", "email": "google@example.com"},
        )
        direccion = EmailAddress(email="google@example.com", verified=True, primary=True)
        return SocialLogin(user=usuario, account=cuenta, email_addresses=[direccion])

    def datos(self, **cambios):
        datos = {
            "email": "google@example.com", "nombres": "Gina", "apellidos": "Soto", "telefono": "",
            "serial": self.serial, "codigo": self.codigo,
        }
        datos.update(cambios)
        return datos

    def test_prellena_los_nombres_de_google(self):
        formulario = RegistroSocialForm(sociallogin=self.sociallogin())
        self.assertEqual(formulario.initial["nombres"], "Gina")
        self.assertEqual(formulario.initial["apellidos"], "Soto")

    def test_exige_tarjeta_valida(self):
        formulario = RegistroSocialForm(self.datos(codigo="AAAA-AAAA-AAAA"), sociallogin=self.sociallogin())
        self.assertFalse(formulario.is_valid())
        self.assertIn("no es válida", " ".join(formulario.non_field_errors()))

    def test_sin_tarjeta_no_pasa(self):
        formulario = RegistroSocialForm(self.datos(serial="", codigo=""), sociallogin=self.sociallogin())
        self.assertFalse(formulario.is_valid())

    def test_con_tarjeta_valida_pasa(self):
        formulario = RegistroSocialForm(self.datos(), sociallogin=self.sociallogin())
        self.assertTrue(formulario.is_valid(), formulario.errors.as_json())
