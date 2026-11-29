from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from apps.dispositivos.models import Dispositivo, EstadoDispositivo, LoteTarjetas
from apps.dispositivos.services import dispositivos as servicio
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.usuarios.tests.utiles import (
    BACKEND,
    crear_administrador,
    crear_cliente,
    crear_operador,
)


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class AccesoDispositivosTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.dispositivo = Dispositivo.objects.get(serial=tarjetas[0][0])
        self.urls_operador = [
            reverse("gestion:dispositivos"),
            reverse("gestion:dispositivo_detalle", args=[self.dispositivo.pk]),
        ]

    def test_anonimo_va_al_login(self):
        for url in self.urls_operador + [reverse("gestion:lotes")]:
            respuesta = self.client.get(url)
            self.assertEqual(respuesta.status_code, 302, url)
            self.assertIn(reverse("account_login"), respuesta["Location"])

    def test_cliente_no_entra(self):
        c = entrar(crear_cliente())
        for url in self.urls_operador + [reverse("gestion:lotes")]:
            self.assertEqual(c.get(url).status_code, 403, url)

    def test_operador_ve_dispositivos_pero_no_lotes(self):
        c = entrar(crear_operador())
        for url in self.urls_operador:
            self.assertEqual(c.get(url).status_code, 200, url)
        self.assertEqual(c.get(reverse("gestion:lotes")).status_code, 403)
        self.assertEqual(c.post(reverse("gestion:lotes"), {"nombre": "X", "cantidad": 1}).status_code, 403)
        self.assertNotContains(c.get(reverse("gestion:panel")), reverse("gestion:lotes"))

    def test_administrador_ve_todo(self):
        c = entrar(crear_administrador())
        for url in self.urls_operador + [reverse("gestion:lotes")]:
            self.assertEqual(c.get(url).status_code, 200, url)
        self.assertContains(c.get(reverse("gestion:panel")), reverse("gestion:lotes"))

    def test_detalle_inexistente(self):
        self.assertEqual(entrar(crear_operador()).get(reverse("gestion:dispositivo_detalle", args=[999999])).status_code, 404)


class ListaDispositivosTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(3)
        self.seriales = [t[0] for t in tarjetas]
        servicio.bloquear(Dispositivo.objects.get(serial=self.seriales[0]).pk, crear_operador(), "Prueba")
        self.c = entrar(crear_operador(correo="otro-operador@example.com", codigo="EMP-002"))

    def test_lista_todo(self):
        respuesta = self.c.get(reverse("gestion:dispositivos"))
        for serial in self.seriales:
            self.assertContains(respuesta, serial)

    def test_filtra_por_estado_y_busqueda(self):
        url = reverse("gestion:dispositivos")
        respuesta = self.c.get(url, {"estado": EstadoDispositivo.BLOQUEADO})
        self.assertContains(respuesta, self.seriales[0])
        self.assertNotContains(respuesta, self.seriales[1])
        respuesta = self.c.get(url, {"q": self.seriales[2]})
        self.assertContains(respuesta, self.seriales[2])
        self.assertNotContains(respuesta, self.seriales[1])

    def test_filtro_invalido_no_rompe(self):
        self.assertEqual(self.c.get(reverse("gestion:dispositivos"), {"estado": "ZZZ", "lote": "99999"}).status_code, 200)


class AccionesDispositivoTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]
        self.dispositivo = Dispositivo.objects.get(serial=self.serial)
        self.operador = entrar(crear_operador())
        self.admin = entrar(crear_administrador(correo="admin2@example.com", codigo="EMP-901"))

    def _url(self, nombre):
        return reverse(f"gestion:{nombre}", args=[self.dispositivo.pk])

    def test_operador_bloquea_y_desbloquea(self):
        detalle = self._url("dispositivo_detalle")
        self.assertRedirects(
            self.operador.post(self._url("dispositivo_bloquear"), {"motivo": "Sospechoso"}),
            detalle, fetch_redirect_response=False,
        )
        self.dispositivo.refresh_from_db()
        self.assertTrue(self.dispositivo.bloqueado)
        self.assertContains(self.operador.get(detalle), "Sospechoso")
        self.assertRedirects(
            self.operador.post(self._url("dispositivo_desbloquear")), detalle, fetch_redirect_response=False
        )
        self.dispositivo.refresh_from_db()
        self.assertFalse(self.dispositivo.bloqueado)

    def test_bloquear_sin_motivo(self):
        respuesta = self.operador.post(self._url("dispositivo_bloquear"), {"motivo": ""}, follow=True)
        self.assertContains(respuesta, "Indique el motivo")
        self.dispositivo.refresh_from_db()
        self.assertFalse(self.dispositivo.bloqueado)

    def test_las_acciones_solo_aceptan_post(self):
        self.assertEqual(self.operador.get(self._url("dispositivo_bloquear")).status_code, 405)

    def test_operador_no_puede_desvincular(self):
        cliente = crear_cliente().cliente
        servicio.vincular_dispositivo(serial=self.serial, codigo=self.codigo, cliente=cliente)
        respuesta = self.operador.post(self._url("dispositivo_desvincular"), {"confirmar": "on"})
        self.assertEqual(respuesta.status_code, 403)
        self.dispositivo.refresh_from_db()
        self.assertEqual(self.dispositivo.cliente, cliente)
        self.assertNotContains(self.operador.get(self._url("dispositivo_detalle")), "Desvincular")

    def test_administrador_desvincula_con_confirmacion(self):
        cliente = crear_cliente().cliente
        servicio.vincular_dispositivo(serial=self.serial, codigo=self.codigo, cliente=cliente)
        self.assertContains(self.admin.get(self._url("dispositivo_detalle")), "Desvincular")
        self.admin.post(self._url("dispositivo_desvincular"), {"nota": "sin confirmar"})
        self.dispositivo.refresh_from_db()
        self.assertEqual(self.dispositivo.cliente, cliente)
        self.admin.post(self._url("dispositivo_desvincular"), {"confirmar": "on", "nota": "Cambio de dueño"})
        self.dispositivo.refresh_from_db()
        self.assertIsNone(self.dispositivo.cliente)

    def test_el_detalle_muestra_el_historial(self):
        respuesta = self.operador.get(self._url("dispositivo_detalle"))
        self.assertContains(respuesta, "Tarjeta generada")


class LotesViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = crear_administrador()
        self.c = entrar(self.admin)
        self.url = reverse("gestion:lotes")

    def test_generar_lote_muestra_los_codigos_una_sola_vez(self):
        respuesta = self.c.post(self.url, {"nombre": "Lote A", "cantidad": 3, "serial_manual": "", "notas": ""})
        self.assertEqual(respuesta.status_code, 200)
        tarjetas = respuesta.context["tarjetas"]
        self.assertEqual(len(tarjetas), 3)
        for serial, codigo in tarjetas:
            self.assertContains(respuesta, serial)
            self.assertContains(respuesta, codigo)
        self.assertContains(respuesta, "serial,codigo")
        self.assertEqual(Dispositivo.objects.count(), 3)
        despues = self.c.get(self.url)
        for _, codigo in tarjetas:
            self.assertNotContains(despues, codigo)
        self.assertContains(despues, "Lote A")

    def test_serial_manual(self):
        respuesta = self.c.post(
            self.url, {"nombre": "Placa de pruebas", "cantidad": 1, "serial_manual": "esp-test-01", "notas": ""}
        )
        self.assertContains(respuesta, "ESP-TEST-01")

    def test_errores_se_muestran_en_el_formulario(self):
        self.c.post(self.url, {"nombre": "Lote A", "cantidad": 1, "serial_manual": "", "notas": ""})
        repetido = self.c.post(self.url, {"nombre": "Lote A", "cantidad": 1, "serial_manual": "", "notas": ""})
        self.assertEqual(repetido.status_code, 400)
        self.assertEqual(LoteTarjetas.objects.count(), 1)
        manual = self.c.post(self.url, {"nombre": "B", "cantidad": 2, "serial_manual": "ESP-TEST-01", "notas": ""})
        self.assertEqual(manual.status_code, 400)
        self.assertContains(manual, "cantidad es 1", status_code=400)

    def test_cantidad_fuera_de_rango(self):
        for cantidad in (0, 501):
            respuesta = self.c.post(self.url, {"nombre": f"L{cantidad}", "cantidad": cantidad})
            self.assertEqual(respuesta.status_code, 400)
        self.assertFalse(LoteTarjetas.objects.exists())


class PanelGestionTests(TestCase):
    def test_el_panel_muestra_el_resumen(self):
        crear_tarjetas(2)
        respuesta = entrar(crear_operador()).get(reverse("gestion:panel"))
        self.assertEqual(respuesta.context["resumen"]["total"], 2)
        self.assertContains(respuesta, reverse("gestion:dispositivos"))
