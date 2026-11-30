from django.test import SimpleTestCase

from apps.telemetria.explicaciones import GENERICA, TEXTOS, explicar
from apps.telemetria.models import TipoAlerta


class ExplicacionesTests(SimpleTestCase):
    def test_hay_explicacion_para_cada_tipo_de_alerta(self):
        self.assertEqual(set(TEXTOS), set(TipoAlerta.values))

    def test_critica_dice_que_hacer_y_es_urgente(self):
        e = explicar("ect", 2)
        self.assertIn("apaga el motor", e.que_hacer)
        self.assertEqual((e.urgencia, e.nivel), ("Atiéndelo pronto", "alta"))

    def test_advertencia_es_menos_urgente_que_la_critica(self):
        critica, advertencia = explicar("volt", 2), explicar("volt", 1)
        self.assertNotEqual(critica.que_hacer, advertencia.que_hacer)
        self.assertEqual(advertencia.nivel, "media")

    def test_informativa_no_pide_hacer_nada(self):
        e = explicar("fuel", 0)
        self.assertIn("solo informativo", e.que_hacer)
        self.assertEqual(e.nivel, "baja")

    def test_tipo_desconocido_usa_el_texto_general(self):
        self.assertEqual(explicar("raro", 1).que_significa, GENERICA[0])

    def test_gas_critico_indica_ventilar_y_salir(self):
        self.assertIn("ventila", explicar("gas", 2).que_hacer.lower())
