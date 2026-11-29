import re

from django.test import SimpleTestCase, override_settings

from apps.dispositivos.services import tarjetas


class TarjetasTests(SimpleTestCase):
    def test_formatos(self):
        for _ in range(50):
            self.assertRegex(tarjetas.generar_serial(), r"^CP-[2-9A-HJKMNP-Z]{8}$")
            self.assertRegex(tarjetas.generar_codigo(), r"^[2-9A-HJKMNP-Z]{4}(-[2-9A-HJKMNP-Z]{4}){2}$")

    def test_alfabeto_sin_caracteres_ambiguos(self):
        self.assertIsNone(re.search(r"[01OIL]", tarjetas.ALFABETO))

    def test_normalizar_codigo(self):
        self.assertEqual(tarjetas.normalizar_codigo("abcd efgh-jklm"), "ABCDEFGHJKLM")
        self.assertEqual(tarjetas.normalizar_codigo(None), "")

    def test_hash_es_estable_y_no_revela_el_codigo(self):
        a = tarjetas.hash_codigo("ABCD-EFGH-JKLM")
        self.assertEqual(a, tarjetas.hash_codigo("abcd efgh jklm"))
        self.assertEqual(len(a), 64)
        self.assertNotIn("ABCD", a)
        self.assertNotEqual(a, tarjetas.hash_codigo("ABCD-EFGH-JKLN"))

    def test_la_clave_cambia_la_huella(self):
        with override_settings(CODIGO_TARJETA_CLAVE="clave-uno"):
            uno = tarjetas.hash_codigo("ABCD-EFGH-JKLM")
        with override_settings(CODIGO_TARJETA_CLAVE="clave-dos"):
            dos = tarjetas.hash_codigo("ABCD-EFGH-JKLM")
        self.assertNotEqual(uno, dos)

    def test_codigos_coinciden(self):
        huella = tarjetas.hash_codigo("ABCD-EFGH-JKLM")
        self.assertTrue(tarjetas.codigos_coinciden(huella, "abcd-efgh-jklm"))
        self.assertFalse(tarjetas.codigos_coinciden(huella, "ABCD-EFGH-JKLN"))
