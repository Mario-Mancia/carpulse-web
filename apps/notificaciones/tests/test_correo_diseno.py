from io import StringIO

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import TestCase

from apps.notificaciones.models import Nivel, TipoNotificacion
from apps.notificaciones.services import correo
from apps.notificaciones.tests.utiles import aviso
from apps.usuarios.tests.utiles import crear_cliente


class DisenoCorreoAvisosTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = crear_cliente("carla@example.com")

    def enviar(self, **extra):
        aviso(self.usuario, 1, correo=True, **extra)
        correo.enviar_pendientes()
        return mail.outbox[0]

    def test_el_html_lleva_la_marca_el_titulo_y_el_nivel(self):
        enviado = self.enviar(nivel=Nivel.CRITICO, tipo=TipoNotificacion.ALERTA, titulo="Alerta crítica en Mi auto")
        html = enviado.alternatives[0][0]
        self.assertIn("CarPulse", html)
        self.assertIn("Alerta crítica en Mi auto", html)
        self.assertIn("Crítico", html)
        self.assertIn("Hola Carla", html)

    def test_cada_nivel_se_dibuja_con_su_estilo(self):
        for nivel, clase in ((Nivel.CRITICO, "chip-critico"), (Nivel.AVISO, "chip-aviso"), (Nivel.INFO, "chip-info")):
            with self.subTest(nivel=nivel):
                mail.outbox.clear()
                self.usuario.notificaciones.all().delete()
                enviado = self.enviar(nivel=nivel, tipo=TipoNotificacion.SISTEMA)
                self.assertIn(f'class="{clase}"', enviado.alternatives[0][0])

    def test_sin_dominio_configurado_no_hay_boton_pero_si_el_texto(self):
        enviado = self.enviar(nivel=Nivel.INFO, tipo=TipoNotificacion.SISTEMA)
        self.assertIn("para ver el detalle", enviado.alternatives[0][0])

    def test_el_html_no_deja_etiquetas_sin_resolver(self):
        enviado = self.enviar(nivel=Nivel.AVISO, tipo=TipoNotificacion.RECORDATORIO)
        html = enviado.alternatives[0][0]
        self.assertNotIn("{%", html)
        self.assertNotIn("{{", html)

    def test_el_texto_dice_lo_mismo_que_antes(self):
        enviado = self.enviar(nivel=Nivel.INFO, tipo=TipoNotificacion.SISTEMA, titulo="Un titulo")
        self.assertIn("Hola Carla", enviado.body)
        self.assertIn("Un titulo", enviado.body)


class DisenoCorreoCuentaTests(TestCase):
    def contexto(self, **extra):
        usuario = crear_cliente("carla@example.com")
        datos = {
            "user": usuario,
            "activate_url": "http://testserver/accounts/confirm-email/abc/",
            "password_reset_url": "http://testserver/accounts/password/reset/key/1-abc/",
            "signup_url": "http://testserver/accounts/signup/",
        }
        datos.update(extra)
        return datos

    def test_los_correos_de_cuenta_se_generan_con_el_enlace(self):
        casos = (
            ("email_confirmation_signup", "activate_url"),
            ("email_confirmation", "activate_url"),
            ("password_reset_key", "password_reset_url"),
            ("unknown_account", "signup_url"),
            ("account_already_exists", "password_reset_url"),
        )
        for prefijo, variable in casos:
            with self.subTest(prefijo=prefijo):
                contexto = self.contexto()
                html = render_to_string(f"account/email/{prefijo}_message.html", contexto)
                self.assertIn("CarPulse", html)
                self.assertIn(contexto[variable], html)
                self.assertNotIn("{%", html)

    def test_los_avisos_de_seguridad_se_generan(self):
        for prefijo in ("password_changed", "password_set", "password_reset", "email_changed", "email_deleted"):
            with self.subTest(prefijo=prefijo):
                html = render_to_string(f"account/email/{prefijo}_message.html", self.contexto(ip="190.0.0.1"))
                self.assertIn("190.0.0.1", html)
                self.assertIn("Si no fuiste tú", html)

    def test_el_texto_de_cuenta_ya_no_dice_example_com(self):
        texto = render_to_string("account/email/base_message.txt", {"current_site": None})
        self.assertNotIn("example.com", texto)
        self.assertIn("CarPulse", texto)


class ComandoProbarCorreoTests(TestCase):
    def test_envia_una_muestra_de_cada_correo(self):
        salida = StringIO()
        call_command("probar_correo", "destino@example.com", stdout=salida)
        self.assertGreaterEqual(len(mail.outbox), 8)
        for enviado in mail.outbox:
            self.assertEqual(enviado.to, ["destino@example.com"])
            self.assertEqual(enviado.alternatives[0][1], "text/html")
            self.assertTrue(enviado.subject.startswith("[Muestra]"))

    def test_guarda_los_html_sin_enviar(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as carpeta:
            call_command("probar_correo", guardar=carpeta, stdout=StringIO())
            archivos = sorted(p.name for p in Path(carpeta).glob("*.html"))
        self.assertIn("aviso-critico.html", archivos)
        self.assertEqual(len(mail.outbox), 0)
