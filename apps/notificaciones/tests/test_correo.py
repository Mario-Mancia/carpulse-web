from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.notificaciones.models import Nivel, Notificacion, TipoNotificacion
from apps.notificaciones.services import correo
from apps.notificaciones.tests.utiles import aviso
from apps.usuarios.tests.utiles import crear_cliente


class CorreoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = crear_cliente("carla@example.com")

    def pendiente(self, n=1, **extra):
        return aviso(self.usuario, n, correo=True, nivel=Nivel.CRITICO, tipo=TipoNotificacion.ALERTA, **extra)

    def test_envia_y_marca_enviado(self):
        n = self.pendiente(1, titulo="Alerta crítica en Mi auto")
        self.assertEqual(correo.enviar_pendientes(), (1, 0))
        self.assertEqual(len(mail.outbox), 1)
        enviado = mail.outbox[0]
        self.assertEqual(enviado.to, ["carla@example.com"])
        self.assertTrue(enviado.subject.startswith("["))
        self.assertIn("Alerta crítica en Mi auto", enviado.subject)
        self.assertIn("Hola Carla", enviado.body)
        self.assertEqual(enviado.alternatives[0][1], "text/html")
        n.refresh_from_db()
        self.assertFalse(n.correo_pendiente)
        self.assertIsNotNone(n.correo_enviado_en)

    def test_no_reenvia_lo_ya_enviado(self):
        self.pendiente(1)
        correo.enviar_pendientes()
        self.assertEqual(correo.enviar_pendientes(), (0, 0))
        self.assertEqual(len(mail.outbox), 1)

    def test_lo_que_no_pidio_correo_no_se_envia(self):
        aviso(self.usuario, 1)
        self.assertEqual(correo.enviar_pendientes(), (0, 0))

    def test_respeta_el_limite_por_ejecucion(self):
        for i in range(1, 4):
            self.pendiente(i)
        self.assertEqual(correo.enviar_pendientes(limite=2), (2, 0))
        self.assertEqual(Notificacion.objects.filter(correo_pendiente=True).count(), 1)

    def test_un_fallo_se_reintenta_y_luego_se_abandona(self):
        n = self.pendiente(1)
        from unittest import mock

        with mock.patch("django.core.mail.message.EmailMultiAlternatives.send", side_effect=OSError("smtp caído")):
            with self.assertLogs("apps.notificaciones.services.correo", level="ERROR"):
                self.assertEqual(correo.enviar_pendientes(), (0, 1))
        n.refresh_from_db()
        self.assertTrue(n.correo_pendiente)
        self.assertEqual(n.correo_intentos, 1)
        Notificacion.objects.filter(pk=n.pk).update(correo_intentos=correo.INTENTOS_MAXIMOS - 1)
        with mock.patch("django.core.mail.message.EmailMultiAlternatives.send", side_effect=OSError("smtp caído")):
            with self.assertLogs("apps.notificaciones.services.correo", level="ERROR"):
                correo.enviar_pendientes()
        n.refresh_from_db()
        self.assertFalse(n.correo_pendiente)

    def test_el_comando_procesa_todo(self):
        self.pendiente(1)
        vieja = aviso(self.usuario, 2)
        Notificacion.objects.filter(pk=vieja.pk).update(creada_en=timezone.now() - timedelta(days=400))
        salida = StringIO()
        call_command("procesar_notificaciones", stdout=salida)
        texto = salida.getvalue()
        self.assertIn("Correos enviados: 1", texto)
        self.assertIn("Avisos eliminados: 1", texto)
        self.assertEqual(len(mail.outbox), 1)

    def test_el_comando_permite_omitir_pasos(self):
        self.pendiente(1)
        call_command("procesar_notificaciones", "--sin-correo", "--sin-recordatorios", "--sin-limpieza", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 0)
