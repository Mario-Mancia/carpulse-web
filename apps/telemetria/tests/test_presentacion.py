from django.test import SimpleTestCase

from apps.telemetria.models import Alerta
from apps.telemetria.presentacion import anotar, describir


def alerta(tipo, severidad=1, codigo=None, v=(None, None, None)):
    return Alerta(tipo=tipo, severidad=severidad, codigo=codigo, valor_1=v[0], valor_2=v[1], valor_3=v[2])


class DescribirTests(SimpleTestCase):
    def test_temperatura_y_voltaje(self):
        self.assertEqual(describir(alerta("ect", 2, v=(118.0, None, None))), ("Sobrecalentamiento del motor", "118 °C"))
        self.assertEqual(describir(alerta("ect", 1, v=(104.0, None, None))).titulo, "Temperatura del motor elevada")
        self.assertEqual(
            describir(alerta("volt", 1, v=(15.2, None, None))), ("Voltaje de la batería fuera de rango", "15.2 V")
        )

    def test_ajuste_de_combustible(self):
        texto = describir(alerta("ltft", 1, v=(-27.5, None, None)))
        self.assertEqual(texto.titulo, "Mezcla de combustible desajustada")
        self.assertEqual(texto.detalle, "Ajuste a largo plazo -27.5 %")

    def test_mil_respeta_la_unidad(self):
        self.assertEqual(describir(alerta("mil", v=(100.0, None, None)), "KM").detalle, "Recorrido con la luz encendida: 100 km")
        self.assertEqual(describir(alerta("mil", v=(100.0, None, None)), "MI").detalle, "Recorrido con la luz encendida: 62 mi")
        self.assertEqual(describir(alerta("mil")).detalle, "")

    def test_codigos_de_falla(self):
        falla = describir(alerta("dtc", 2, "P0301"))
        self.assertEqual(falla.titulo, "Código de falla P0301")
        self.assertIn("falla de encendido", falla.detalle)
        otro = describir(alerta("dtc", 1, "P0420"))
        self.assertEqual(otro.detalle, "Código nuevo detectado")
        self.assertNotIn("encendido", describir(alerta("dtc", 1, "P0309")).detalle)

    def test_datos_congelados(self):
        texto = describir(alerta("ff", 0, "P0171", (2500.0, 95.0, -3.5)))
        self.assertEqual(texto.titulo, "Datos congelados del código P0171")
        self.assertEqual(texto.detalle, "2500 RPM · Motor 95 °C · Combustible -3.5 %")

    def test_cabina_gas_y_sensores(self):
        self.assertEqual(describir(alerta("cab", 1, v=(55.0, None, None))).detalle, "55.0 °C")
        self.assertEqual(describir(alerta("gas", 1, v=(480.0, None, None))).titulo, "Gas detectado en la cabina")
        self.assertIn("crítico", describir(alerta("gas", 2, v=(900.0, None, None))).titulo)
        self.assertEqual(describir(alerta("hw", 0, "DHT11", (0.0, None, None))).titulo, "Sensor DHT11 sin lectura")
        self.assertEqual(describir(alerta("hw", 0, "DHT11", (1.0, None, None))).titulo, "Sensor DHT11 funcionando de nuevo")

    def test_anotar_agrega_texto_y_color(self):
        lista = anotar([alerta("ect", 2, v=(118.0, None, None)), alerta("cab", 0)])
        self.assertEqual(lista[0].clase, "danger")
        self.assertEqual(lista[1].clase, "secondary")
        self.assertEqual(lista[0].texto.titulo, "Sobrecalentamiento del motor")
