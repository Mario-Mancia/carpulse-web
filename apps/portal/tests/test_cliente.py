from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from apps.core.models import ConfiguracionPlataforma
from apps.dispositivos.models import Dispositivo
from apps.dispositivos.services.dispositivos import vincular_dispositivo
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class AccesoClienteTests(TestCase):
    def test_anonimo_y_personal(self):
        urls = [reverse("customer:agregar_dispositivo"), reverse("customer:ajustes")]
        operador = entrar(crear_operador())
        administrador = entrar(crear_administrador())
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302, url)
            self.assertEqual(operador.get(url).status_code, 403, url)
            self.assertEqual(administrador.get(url).status_code, 403, url)


class PanelClienteTests(TestCase):
    def setUp(self):
        cache.clear()
        _, self.tarjetas = crear_tarjetas(3)
        self.usuario = crear_cliente()
        self.c = entrar(self.usuario)

    def test_sin_dispositivos(self):
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "Todavía no tienes dispositivos")
        self.assertContains(respuesta, reverse("customer:agregar_dispositivo"))

    def test_lista_sus_dispositivos_y_no_los_ajenos(self):
        serial, codigo = self.tarjetas[0]
        vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.usuario.cliente)
        ajeno = crear_cliente(correo="ajeno@example.com")
        serial2, codigo2 = self.tarjetas[1]
        vincular_dispositivo(serial=serial2, codigo=codigo2, cliente=ajeno.cliente)
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, serial)
        self.assertNotContains(respuesta, serial2)

    def test_agregar_tarjeta(self):
        serial, codigo = self.tarjetas[0]
        url = reverse("customer:agregar_dispositivo")
        self.assertEqual(self.c.get(url).status_code, 200)
        respuesta = self.c.post(url, {"serial": serial, "codigo": codigo})
        self.assertRedirects(respuesta, reverse("customer:panel"), fetch_redirect_response=False)
        self.assertEqual(Dispositivo.objects.get(serial=serial).cliente, self.usuario.cliente)

    def test_tarjeta_incorrecta(self):
        serial, _ = self.tarjetas[0]
        respuesta = self.c.post(reverse("customer:agregar_dispositivo"), {"serial": serial, "codigo": "AAAA-AAAA-AAAA"})
        self.assertEqual(respuesta.status_code, 400)
        self.assertContains(respuesta, "no es válida", status_code=400)
        self.assertIsNone(Dispositivo.objects.get(serial=serial).cliente)

    def test_limite_de_dispositivos(self):
        ConfiguracionPlataforma.objects.update(max_vehiculos_por_cliente=1)
        cache.clear()
        (s1, c1), (s2, c2) = self.tarjetas[0], self.tarjetas[1]
        vincular_dispositivo(serial=s1, codigo=c1, cliente=self.usuario.cliente)
        self.assertNotContains(self.c.get(reverse("customer:panel")), reverse("customer:agregar_dispositivo"))
        respuesta = self.c.post(reverse("customer:agregar_dispositivo"), {"serial": s2, "codigo": c2})
        self.assertEqual(respuesta.status_code, 400)
        self.assertContains(respuesta, "máximo", status_code=400)
        self.assertIsNone(Dispositivo.objects.get(serial=s2).cliente)


class AjustesClienteTests(TestCase):
    def setUp(self):
        self.usuario = crear_cliente()
        self.c = entrar(self.usuario)
        self.url = reverse("customer:ajustes")

    def test_guardar(self):
        respuesta = self.c.post(
            self.url,
            {
                "nombres": "Carlota", "apellidos": "Ruiz", "telefono": "",
                "unidad_distancia": "MI", "unidad_volumen": "GAL", "notificar_correo": "on",
            },
        )
        self.assertRedirects(respuesta, self.url, fetch_redirect_response=False)
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.nombres, "Carlota")
        self.assertEqual(self.usuario.cliente.unidad_distancia, "MI")

    def test_invalido(self):
        respuesta = self.c.post(
            self.url, {"nombres": "", "apellidos": "Ruiz", "unidad_distancia": "KM", "unidad_volumen": "L"}
        )
        self.assertEqual(respuesta.status_code, 400)
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.nombres, "Carla")
