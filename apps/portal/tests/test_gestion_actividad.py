from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from apps.telemetria.models import Sincronizacion
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class ActividadGestionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        crear_alerta(self.dispositivo, 2, tipo="cab", severidad=1, valor_1=55.0)
        Sincronizacion.objects.create(
            dispositivo=self.dispositivo, eventos_recibidos=2, eventos_nuevos=2
        )
        self.operador = entrar(crear_operador())
        self.admin = entrar(crear_administrador())
        self.detalle = reverse("gestion:dispositivo_detalle", args=[self.dispositivo.pk])
        self.alertas = reverse("gestion:dispositivo_alertas", args=[self.dispositivo.pk])

    def test_operador_ve_cifras_pero_no_el_detalle_de_las_alertas(self):
        respuesta = self.operador.get(self.detalle)
        self.assertContains(respuesta, "Actividad")
        self.assertContains(respuesta, "Sincronizaciones (24 h)")
        self.assertNotContains(respuesta, "Sobrecalentamiento")
        self.assertNotContains(respuesta, self.alertas)
        self.assertEqual(self.operador.get(self.alertas).status_code, 403)

    def test_administrador_ve_el_historial(self):
        self.assertContains(self.admin.get(self.detalle), self.alertas)
        respuesta = self.admin.get(self.alertas)
        self.assertContains(respuesta, "Sobrecalentamiento del motor")
        self.assertContains(respuesta, "Temperatura alta en la cabina")
        self.assertContains(respuesta, self.usuario.correo)
        filtrada = self.admin.get(self.alertas, {"severidad": "2"})
        self.assertNotContains(filtrada, "Temperatura alta en la cabina")

    def test_cliente_y_anonimo_no_entran(self):
        self.assertEqual(self.client.get(self.alertas).status_code, 302)
        self.assertEqual(entrar(crear_cliente("otro@example.com")).get(self.alertas).status_code, 403)
        self.assertEqual(self.client.get(self.detalle).status_code, 302)

    def test_alertas_de_dispositivo_inexistente(self):
        self.assertEqual(self.admin.get(reverse("gestion:dispositivo_alertas", args=[999999])).status_code, 404)

    def test_el_panel_muestra_la_actividad_global(self):
        for c in (self.operador, self.admin):
            respuesta = c.get(reverse("gestion:panel"))
            self.assertContains(respuesta, "Alertas nuevas (24 h)")
            self.assertContains(respuesta, "Envíos recibidos (24 h)")
