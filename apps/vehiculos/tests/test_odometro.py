from datetime import datetime, timedelta, timezone

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.telemetria.tests.utiles import cliente_con_dispositivo
from apps.vehiculos.models import ODOMETRO_MAXIMO
from apps.vehiculos.services.vehiculos import REFRESCO_ODOMETRO, aplicar_reporte

AHORA = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


class OdometroTests(TestCase):
    def setUp(self):
        _, dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = dispositivo.vehiculo

    def recargar(self):
        self.vehiculo.refresh_from_db()
        return self.vehiculo

    def test_nace_sin_kilometraje(self):
        self.assertIsNone(self.vehiculo.odometro_km)
        self.assertIsNone(self.vehiculo.odometro_en)

    def test_guarda_el_kilometraje_con_su_hora(self):
        self.assertTrue(aplicar_reporte(self.vehiculo, odometro=152340, ahora=AHORA))
        vehiculo = self.recargar()
        self.assertEqual((vehiculo.odometro_km, vehiculo.odometro_en), (152340, AHORA))

    def test_cero_es_un_valor_valido(self):
        self.assertTrue(aplicar_reporte(self.vehiculo, odometro=0, ahora=AHORA))
        self.assertEqual(self.recargar().odometro_km, 0)

    def test_el_maximo_es_valido_y_lo_que_pasa_no(self):
        self.assertTrue(aplicar_reporte(self.vehiculo, odometro=ODOMETRO_MAXIMO, ahora=AHORA))
        self.assertEqual(self.recargar().odometro_km, ODOMETRO_MAXIMO)
        self.assertFalse(aplicar_reporte(self.vehiculo, odometro=ODOMETRO_MAXIMO + 1, ahora=AHORA))
        self.assertEqual(self.recargar().odometro_km, ODOMETRO_MAXIMO)

    def test_ignora_lo_que_no_es_un_entero_valido(self):
        for malo in (None, -1, True, False, "152340", 152340.5, [1], {"km": 1}, float("nan")):
            with self.subTest(valor=malo):
                self.assertFalse(aplicar_reporte(self.vehiculo, odometro=malo, ahora=AHORA))
        vehiculo = self.recargar()
        self.assertIsNone(vehiculo.odometro_km)
        self.assertIsNone(vehiculo.odometro_en)

    def test_mismo_valor_no_reescribe_antes_de_una_hora(self):
        aplicar_reporte(self.vehiculo, odometro=1000, ahora=AHORA)
        antes = AHORA + REFRESCO_ODOMETRO - timedelta(minutes=1)
        self.assertFalse(aplicar_reporte(self.vehiculo, odometro=1000, ahora=antes))
        self.assertEqual(self.recargar().odometro_en, AHORA)

    def test_mismo_valor_renueva_la_hora_pasada_una_hora(self):
        aplicar_reporte(self.vehiculo, odometro=1000, ahora=AHORA)
        despues = AHORA + REFRESCO_ODOMETRO
        self.assertTrue(aplicar_reporte(self.vehiculo, odometro=1000, ahora=despues))
        self.assertEqual(self.recargar().odometro_en, despues)

    def test_un_valor_distinto_se_guarda_enseguida_aunque_sea_menor(self):
        aplicar_reporte(self.vehiculo, odometro=5000, ahora=AHORA)
        otra_hora = AHORA + timedelta(minutes=5)
        self.assertTrue(aplicar_reporte(self.vehiculo, odometro=4990, ahora=otra_hora))
        vehiculo = self.recargar()
        self.assertEqual((vehiculo.odometro_km, vehiculo.odometro_en), (4990, otra_hora))

    def test_no_toca_lo_demas_del_vehiculo(self):
        aplicar_reporte(self.vehiculo, vin="1HGBH41JXMN109186", odometro=10, ahora=AHORA)
        vehiculo = self.recargar()
        self.assertEqual((vehiculo.vin, vehiculo.odometro_km), ("1HGBH41JXMN109186", 10))

    def test_el_modelo_rechaza_un_kilometraje_fuera_de_rango(self):
        self.vehiculo.odometro_km = ODOMETRO_MAXIMO + 1
        with self.assertRaises(ValidationError):
            self.vehiculo.full_clean()
