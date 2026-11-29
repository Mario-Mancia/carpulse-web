from decimal import Decimal

from django.test import SimpleTestCase

from apps.core import unidades


class ConversionTests(SimpleTestCase):
    def test_distancia(self):
        self.assertEqual(unidades.a_km(5000, "KM"), 5000)
        self.assertEqual(unidades.a_km(5000, "MI"), 8047)
        self.assertEqual(unidades.de_km(8047, "MI"), 5000)
        self.assertEqual(unidades.de_km(8047, "KM"), 8047)
        self.assertEqual(unidades.a_km("12.5", "KM"), 13)  # redondea hacia arriba la mitad

    def test_ida_y_vuelta_no_cambia_lo_escrito(self):
        for valor in (0, 1, 99, 5000, 123456):
            self.assertEqual(unidades.de_km(unidades.a_km(valor, "MI"), "MI"), valor)

    def test_volumen(self):
        self.assertEqual(unidades.a_litros("10", "GAL"), Decimal("37.85"))
        self.assertEqual(unidades.de_litros(Decimal("37.85"), "GAL"), Decimal("10.00"))
        self.assertEqual(unidades.a_litros("35.5", "L"), Decimal("35.50"))
        self.assertEqual(unidades.a_litros("0.004", "L"), Decimal("0.00"))

    def test_siglas(self):
        self.assertEqual((unidades.sigla_distancia("KM"), unidades.sigla_distancia("MI")), ("km", "mi"))
        self.assertEqual((unidades.sigla_volumen("L"), unidades.sigla_volumen("GAL")), ("L", "gal"))


class TextoTests(SimpleTestCase):
    def test_distancia_y_volumen(self):
        self.assertEqual(unidades.texto_distancia(12345, "KM"), "12 345 km")
        self.assertEqual(unidades.texto_distancia(8047, "MI"), "5 000 mi")
        self.assertEqual(unidades.texto_volumen(Decimal("1234.5"), "L"), "1 234.50 L")
        self.assertEqual(unidades.texto_volumen(Decimal("37.85"), "GAL"), "10.00 gal")

    def test_consumo(self):
        self.assertEqual(unidades.texto_consumo(400, Decimal("40"), "KM", "L"), "10.0 km/L")
        self.assertEqual(unidades.texto_consumo(400, Decimal("40"), "MI", "GAL"), "23.5 mi/gal")
        self.assertEqual(unidades.texto_consumo(400, 0, "KM", "L"), "—")

    def test_costo(self):
        self.assertEqual(unidades.texto_costo(Decimal("1234.5")), "$1 234.50")
        self.assertEqual(unidades.texto_costo(None), "—")
