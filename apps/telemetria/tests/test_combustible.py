from datetime import datetime, timezone

from django.test import SimpleTestCase, TestCase

from apps.portal.filtros import FiltroAlertasForm
from apps.telemetria.models import Alerta, TipoAlerta
from apps.telemetria.presentacion import anotar, describir
from apps.telemetria.selectors.alertas import alertas_de_vehiculo
from apps.telemetria.services.ingesta import procesar_sincronizacion
from apps.telemetria.tests.utiles import carga, cliente_con_dispositivo, crear_alerta, evento

AHORA = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
EPOCH = int(AHORA.timestamp())


def alerta(severidad, v1):
    return Alerta(tipo="fuel", severidad=severidad, valor_1=v1)


class TextoCombustibleTests(SimpleTestCase):
    def test_advertencia(self):
        self.assertEqual(describir(alerta(1, 14.2)), ("Nivel de combustible bajo", "14 % del tanque"))

    def test_critica(self):
        self.assertEqual(describir(alerta(2, 6.0)), ("Combustible casi agotado", "6 % del tanque"))

    def test_sin_valor_no_inventa_detalle(self):
        self.assertEqual(describir(alerta(1, None)), ("Nivel de combustible bajo", ""))

    def test_anotar_pone_el_color(self):
        a, b = anotar([alerta(1, 12.0), alerta(2, 5.0)])
        self.assertEqual((a.clase, b.clase), ("warning", "danger"))
        self.assertEqual(b.texto.titulo, "Combustible casi agotado")


class TipoCombustibleTests(TestCase):
    def setUp(self):
        _, self.dispositivo, _ = cliente_con_dispositivo()

    def test_es_un_tipo_valido_y_cabe_en_la_columna(self):
        self.assertIn("fuel", TipoAlerta.values)
        self.assertLessEqual(len("fuel"), Alerta._meta.get_field("tipo").max_length)

    def test_la_base_acepta_la_alerta(self):
        creada = crear_alerta(self.dispositivo, tipo="fuel", severidad=1, valor_1=12.0)
        creada.refresh_from_db()
        self.assertEqual((creada.tipo, creada.valor_1), ("fuel", 12.0))

    def test_el_filtro_ofrece_y_aplica_el_tipo(self):
        self.assertIn("fuel", [valor for valor, _ in FiltroAlertasForm().fields["tipo"].choices])
        crear_alerta(self.dispositivo, 1, tipo="fuel", severidad=1, valor_1=12.0)
        crear_alerta(self.dispositivo, 2, tipo="ect")
        encontradas = alertas_de_vehiculo(self.dispositivo.vehiculo, tipo="fuel")
        self.assertEqual([a.tipo for a in encontradas], ["fuel"])

    def test_la_ingesta_guarda_la_alerta_del_firmware(self):
        envio = carga([evento(1, tipo="fuel", sev=1, v=(12.5,))], epoch=EPOCH)
        resultado = procesar_sincronizacion(self.dispositivo, envio, ahora=AHORA)
        self.assertEqual((resultado["accepted"], resultado["nuevos"], resultado["descartados"]), (["7-1"], 1, 0))
        guardada = Alerta.objects.get(id_evento="7-1")
        self.assertEqual((guardada.tipo, guardada.severidad, guardada.valor_1), ("fuel", 1, 12.5))
        self.assertEqual(guardada.vehiculo, self.dispositivo.vehiculo)

    def test_la_critica_tambien_llega(self):
        envio = carga([evento(2, tipo="fuel", sev=2, v=(5.0,))], epoch=EPOCH)
        procesar_sincronizacion(self.dispositivo, envio, ahora=AHORA)
        self.assertEqual(Alerta.objects.get(id_evento="7-2").severidad, 2)


class KilometrajeEnLaIngestaTests(TestCase):
    def setUp(self):
        _, self.dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = self.dispositivo.vehiculo

    def enviar(self, eventos=(), **extra):
        envio = carga(list(eventos), epoch=EPOCH)
        envio.update(extra)
        return procesar_sincronizacion(self.dispositivo, envio, ahora=AHORA)

    def test_envio_corto_sin_alertas_guarda_el_kilometraje(self):
        resultado = self.enviar(odo=152340)
        self.assertEqual((resultado["accepted"], resultado["nuevos"]), ([], 0))
        self.vehiculo.refresh_from_db()
        self.assertEqual((self.vehiculo.odometro_km, self.vehiculo.odometro_en), (152340, AHORA))

    def test_viaja_junto_con_las_alertas(self):
        resultado = self.enviar([evento(1, tipo="fuel", sev=1, v=(10.0,))], odo=800)
        self.assertEqual(resultado["accepted"], ["7-1"])
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.odometro_km, 800)

    def test_sin_odo_no_cambia_nada(self):
        self.enviar(odo=500)
        self.enviar()
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.odometro_km, 500)

    def test_valores_invalidos_se_ignoran_sin_romper_el_envio(self):
        for malo in ("abc", -3, 3_000_000, True, 1.5, None, [7]):
            with self.subTest(valor=malo):
                resultado = self.enviar([evento(1)], odo=malo)
                self.assertEqual(resultado["accepted"], ["7-1"])
        self.vehiculo.refresh_from_db()
        self.assertIsNone(self.vehiculo.odometro_km)

    def test_cada_envio_queda_registrado(self):
        self.enviar(odo=1)
        self.assertEqual(self.dispositivo.sincronizaciones.count(), 1)
