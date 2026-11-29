from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.selectors import control as selector
from apps.control.tests.utiles import vehiculo_de_prueba


class KilometrajeDelDispositivoTests(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()
        self.ahora = timezone.now()
        self.hoy = timezone.localdate()

    def dispositivo(self, km, hace=timedelta(0)):
        self.vehiculo.odometro_km = km
        self.vehiculo.odometro_en = self.ahora - hace
        self.vehiculo.save(update_fields=["odometro_km", "odometro_en"])

    def servicio(self, km, tipo="aceite"):
        return Mantenimiento.objects.create(vehiculo=self.vehiculo, tipo=tipo, fecha=self.hoy, kilometraje=km)

    def recarga(self, km):
        return Recarga.objects.create(vehiculo=self.vehiculo, fecha=self.hoy, kilometraje=km, litros=Decimal("30"))

    def test_sin_ningun_dato(self):
        k = selector.kilometraje(self.vehiculo, self.ahora)
        self.assertEqual((k.km, k.origen, k.dispositivo_obsoleto), (None, "", False))
        self.assertIsNone(selector.kilometraje_actual(self.vehiculo, self.ahora))

    def test_solo_manual(self):
        self.servicio(10000)
        self.recarga(12000)
        k = selector.kilometraje(self.vehiculo, self.ahora)
        self.assertEqual((k.km, k.origen, k.dispositivo_obsoleto), (12000, "manual", False))

    def test_solo_dispositivo(self):
        self.dispositivo(152340)
        k = selector.kilometraje(self.vehiculo, self.ahora)
        self.assertEqual((k.km, k.origen), (152340, "dispositivo"))
        self.assertEqual(k.actualizado_en, self.vehiculo.odometro_en)

    def test_el_dispositivo_manda_aunque_los_registros_manuales_sean_mayores(self):
        self.servicio(200000)
        self.dispositivo(152340)
        self.assertEqual(selector.kilometraje_actual(self.vehiculo, self.ahora), 152340)

    def test_el_dispositivo_manda_aunque_los_registros_manuales_sean_menores(self):
        self.servicio(10000)
        self.dispositivo(152340, hace=timedelta(days=3))
        self.assertEqual(selector.kilometraje(self.vehiculo, self.ahora).origen, "dispositivo")

    def test_a_los_siete_dias_justos_todavia_vale(self):
        self.dispositivo(5000, hace=timedelta(days=7))
        self.assertEqual(selector.kilometraje(self.vehiculo, self.ahora).origen, "dispositivo")

    def test_pasados_siete_dias_vuelve_al_maximo_manual(self):
        self.servicio(10000)
        self.recarga(10500)
        self.dispositivo(152340, hace=timedelta(days=7, seconds=1))
        k = selector.kilometraje(self.vehiculo, self.ahora)
        self.assertEqual((k.km, k.origen, k.dispositivo_obsoleto), (10500, "manual", True))

    def test_obsoleto_y_sin_registros_no_inventa_kilometraje(self):
        self.dispositivo(152340, hace=timedelta(days=30))
        k = selector.kilometraje(self.vehiculo, self.ahora)
        self.assertEqual((k.km, k.origen, k.dispositivo_obsoleto), (None, "", True))

    def test_odometro_vigente(self):
        self.assertIsNone(selector.odometro_vigente(self.vehiculo, self.ahora))
        self.dispositivo(77, hace=timedelta(hours=2))
        self.assertEqual(selector.odometro_vigente(self.vehiculo, self.ahora), 77)
        self.dispositivo(77, hace=timedelta(days=8))
        self.assertIsNone(selector.odometro_vigente(self.vehiculo, self.ahora))

    def test_los_recordatorios_usan_el_kilometraje_del_dispositivo(self):
        self.servicio(10000, "aceite")
        Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="aceite", cada_km=5000)
        antes = {e.recordatorio.tipo: e.estado for e in selector.estados_recordatorios(self.vehiculo, self.hoy)}
        self.assertEqual(antes["aceite"], "al_dia")
        self.dispositivo(16000)
        despues = {e.recordatorio.tipo: e for e in selector.estados_recordatorios(self.vehiculo, self.hoy)}
        self.assertEqual(despues["aceite"].estado, "vencido")
        self.assertEqual(despues["aceite"].restante_km, -1000)
