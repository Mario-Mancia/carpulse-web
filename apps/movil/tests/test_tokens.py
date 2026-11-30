from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.movil.models import TokenMovil
from apps.movil.servicios import tokens
from apps.usuarios.tests.utiles import crear_cliente


class TokensTests(TestCase):
    def setUp(self):
        self.usuario = crear_cliente()

    def test_solo_se_guarda_la_huella(self):
        token, registro = tokens.emitir(self.usuario, dispositivo="Pixel 8")
        self.assertTrue(token.startswith("cpm_"))
        self.assertNotIn(token, registro.huella)
        self.assertEqual(registro.huella, tokens.huella_de(token))
        self.assertEqual(len(registro.huella), 64)
        self.assertFalse(TokenMovil.objects.filter(huella=token).exists())
        self.assertEqual(registro.dispositivo, "Pixel 8")

    def test_buscar(self):
        token, registro = tokens.emitir(self.usuario)
        self.assertEqual(tokens.buscar(token), registro)
        self.assertIsNone(tokens.buscar(None))
        self.assertIsNone(tokens.buscar(""))
        self.assertIsNone(tokens.buscar("cpm_otro"))
        self.assertIsNone(tokens.buscar(token[4:]))
        self.assertIsNone(tokens.buscar(token + "x"))

    def test_un_token_revocado_o_vencido_no_sirve(self):
        token, registro = tokens.emitir(self.usuario)
        self.assertIsNone(tokens.buscar(token, ahora=timezone.now() + timedelta(days=31)))
        tokens.revocar(registro)
        self.assertIsNone(tokens.buscar(token))

    def test_la_vigencia_se_configura(self):
        with self.settings(API_MOVIL_DIAS_TOKEN=5):
            _, registro = tokens.emitir(self.usuario)
        self.assertLess(registro.expira_en - timezone.now(), timedelta(days=5, minutes=1))
        self.assertGreater(registro.expira_en - timezone.now(), timedelta(days=4, hours=23))

    def test_revocar_otros(self):
        a, registro_a = tokens.emitir(self.usuario)
        b, _ = tokens.emitir(self.usuario)
        c, _ = tokens.emitir(self.usuario)
        self.assertEqual(tokens.revocar_otros(self.usuario, excepto_pk=registro_a.pk), 2)
        self.assertIsNotNone(tokens.buscar(a))
        self.assertIsNone(tokens.buscar(b))
        self.assertIsNone(tokens.buscar(c))

    def test_revocar_otros_no_toca_a_otras_personas(self):
        otro = crear_cliente("otro@example.com")
        token_otro, _ = tokens.emitir(otro)
        tokens.emitir(self.usuario)
        tokens.revocar_otros(self.usuario)
        self.assertIsNotNone(tokens.buscar(token_otro))

    def test_el_uso_se_anota_a_lo_sumo_cada_diez_minutos(self):
        _, registro = tokens.emitir(self.usuario)
        ahora = timezone.now()
        tokens.registrar_uso(registro, "10.0.0.1", ahora=ahora)
        registro.refresh_from_db()
        self.assertEqual(registro.ultimo_uso_en, ahora)
        self.assertEqual(registro.ip, "10.0.0.1")
        tokens.registrar_uso(registro, "10.0.0.2", ahora=ahora + timedelta(minutes=5))
        registro.refresh_from_db()
        self.assertEqual(registro.ultimo_uso_en, ahora)
        tokens.registrar_uso(registro, "10.0.0.2", ahora=ahora + timedelta(minutes=11))
        registro.refresh_from_db()
        self.assertEqual(registro.ip, "10.0.0.2")

    def test_purgar_borra_solo_lo_viejo(self):
        viejo, _ = tokens.emitir(self.usuario, ahora=timezone.now() - timedelta(days=100))
        revocado_viejo, registro = tokens.emitir(self.usuario)
        TokenMovil.objects.filter(pk=registro.pk).update(revocado_en=timezone.now() - timedelta(days=40))
        reciente, _ = tokens.emitir(self.usuario)
        self.assertEqual(tokens.purgar(), 2)
        self.assertEqual(TokenMovil.objects.count(), 1)
        self.assertIsNotNone(tokens.buscar(reciente))

    def test_comando_de_limpieza(self):
        tokens.emitir(self.usuario, ahora=timezone.now() - timedelta(days=100))
        from io import StringIO

        salida = StringIO()
        call_command("purgar_tokens_movil", stdout=salida)
        self.assertIn("1", salida.getvalue())
        self.assertEqual(TokenMovil.objects.count(), 0)
