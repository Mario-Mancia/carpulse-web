from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.core.unidades import de_km, texto_distancia
from apps.usuarios.tests.utiles import BACKEND


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.c = Client()
        self.c.force_login(self.usuario, backend=BACKEND)
        self.hoy = timezone.localdate()

    def url(self, nombre, *args):
        return reverse(f"customer:{nombre}", args=[self.vehiculo.pk, *args])

    def dispositivo(self, km, hace=timedelta(0)):
        self.vehiculo.odometro_km = km
        self.vehiculo.odometro_en = timezone.now() - hace
        self.vehiculo.save(update_fields=["odometro_km", "odometro_en"])

    def servicio(self, km):
        return Mantenimiento.objects.create(vehiculo=self.vehiculo, tipo="aceite", fecha=self.hoy, kilometraje=km)


class PantallaDeControlTests(Base):
    def test_muestra_el_kilometraje_del_dispositivo(self):
        self.dispositivo(152340)
        respuesta = self.c.get(self.url("control"))
        self.assertContains(respuesta, "Kilometraje del dispositivo")
        self.assertContains(respuesta, f"<strong>{texto_distancia(152340, 'KM')}</strong>")
        self.assertNotContains(respuesta, "Último kilometraje registrado")

    def test_sin_dispositivo_muestra_el_manual(self):
        self.servicio(10000)
        respuesta = self.c.get(self.url("control"))
        self.assertContains(respuesta, "Último kilometraje registrado")
        self.assertContains(respuesta, f"<strong>{texto_distancia(10000, 'KM')}</strong>")
        self.assertNotContains(respuesta, "Kilometraje del dispositivo")
        self.assertNotContains(respuesta, "desde hace más de 7 días")

    def test_si_el_dispositivo_dejo_de_reportar_lo_avisa_y_usa_el_manual(self):
        self.servicio(10000)
        self.dispositivo(152340, hace=timedelta(days=9))
        respuesta = self.c.get(self.url("control"))
        self.assertContains(respuesta, "Último kilometraje registrado")
        self.assertContains(respuesta, "desde hace más de 7 días")

    def test_sin_nada_explica_de_donde_sale(self):
        self.assertContains(self.c.get(self.url("control")), "Aún no hay kilometraje registrado")

    def test_respeta_las_millas(self):
        cliente = self.usuario.cliente
        cliente.unidad_distancia = "MI"
        cliente.save()
        self.dispositivo(160934)
        self.assertContains(self.c.get(self.url("control")), f"<strong>{texto_distancia(160934, 'MI')}</strong>")


class PrellenadoDelKilometrajeTests(Base):
    def test_servicio_nuevo_trae_el_kilometraje_del_dispositivo(self):
        self.dispositivo(152340)
        respuesta = self.c.get(self.url("mantenimiento_nuevo"))
        self.assertContains(respuesta, 'value="152340"')
        self.assertContains(respuesta, "Se tomó del odómetro del dispositivo")

    def test_recarga_nueva_trae_el_kilometraje_del_dispositivo(self):
        self.dispositivo(152340)
        respuesta = self.c.get(self.url("recarga_nueva"))
        self.assertContains(respuesta, 'value="152340"')
        self.assertContains(respuesta, "Se tomó del odómetro del dispositivo")

    def test_en_millas_se_convierte(self):
        cliente = self.usuario.cliente
        cliente.unidad_distancia = "MI"
        cliente.save()
        self.dispositivo(152340)
        self.assertContains(self.c.get(self.url("mantenimiento_nuevo")), f'value="{de_km(152340, "MI")}"')

    def test_sin_dispositivo_no_se_prellena_ni_con_registros_manuales(self):
        self.servicio(10000)
        for nombre in ("mantenimiento_nuevo", "recarga_nueva"):
            respuesta = self.c.get(self.url(nombre))
            self.assertNotContains(respuesta, 'value="10000"')
            self.assertNotContains(respuesta, "Se tomó del odómetro")

    def test_si_el_dato_es_viejo_no_se_prellena(self):
        self.dispositivo(152340, hace=timedelta(days=8))
        respuesta = self.c.get(self.url("mantenimiento_nuevo"))
        self.assertNotContains(respuesta, 'value="152340"')

    def test_el_recordatorio_no_lleva_kilometraje(self):
        self.dispositivo(152340)
        respuesta = self.c.get(self.url("recordatorio_nuevo"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'value="152340"')

    def test_editar_conserva_el_valor_guardado(self):
        servicio = self.servicio(9000)
        self.dispositivo(152340)
        respuesta = self.c.get(self.url("mantenimiento_editar", servicio.pk))
        self.assertContains(respuesta, 'value="9000"')
        self.assertNotContains(respuesta, 'value="152340"')
        self.assertNotContains(respuesta, "Se tomó del odómetro")

    def test_el_cliente_puede_corregirlo_al_guardar(self):
        self.dispositivo(152340)
        datos = {"tipo": "aceite", "fecha": self.hoy.isoformat(), "kilometraje": "152000", "costo": "", "taller": "", "notas": ""}
        respuesta = self.c.post(self.url("mantenimiento_nuevo"), datos)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Mantenimiento.objects.get().kilometraje, 152000)

    def test_una_recarga_guardada_no_cambia_el_kilometraje_del_dispositivo(self):
        self.dispositivo(152340)
        datos = {"fecha": self.hoy.isoformat(), "kilometraje": "152350", "litros": "30", "costo": "", "tanque_lleno": "on"}
        self.assertEqual(self.c.post(self.url("recarga_nueva"), datos).status_code, 302)
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.odometro_km, 152340)
        self.assertEqual(Recarga.objects.get().litros, Decimal("30.00"))
