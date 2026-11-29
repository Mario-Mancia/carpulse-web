from datetime import datetime, timedelta, timezone

from django.test import TestCase, override_settings

from apps.telemetria.models import Alerta, Sincronizacion
from apps.telemetria.services.ingesta import ErrorIngesta, procesar_sincronizacion
from apps.telemetria.tests.utiles import carga, cliente_con_dispositivo, evento
from apps.vehiculos.models import Vehiculo

AHORA = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
EPOCH = int(AHORA.timestamp())


class IngestaTests(TestCase):
    def setUp(self):
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()

    def enviar(self, eventos, **extra):
        extra.setdefault("epoch", EPOCH)
        return procesar_sincronizacion(self.dispositivo, carga(eventos, **extra), ip="127.0.0.1", ahora=AHORA)

    def test_guarda_las_alertas_y_las_confirma(self):
        resultado = self.enviar([evento(1), evento(2, tipo="volt", sev=1, v=(15.2,))])
        self.assertEqual(resultado["accepted"], ["7-1", "7-2"])
        self.assertEqual((resultado["nuevos"], resultado["duplicados"], resultado["descartados"]), (2, 0, 0))
        self.assertEqual(Alerta.objects.filter(dispositivo=self.dispositivo).count(), 2)
        alerta = Alerta.objects.get(id_evento="7-1")
        self.assertEqual(alerta.vehiculo, self.dispositivo.vehiculo)
        self.assertEqual(alerta.valor_1, 115.0)
        sincronizacion = Sincronizacion.objects.get(dispositivo=self.dispositivo)
        self.assertEqual((sincronizacion.eventos_recibidos, sincronizacion.eventos_nuevos), (2, 2))
        self.assertEqual(sincronizacion.ip, "127.0.0.1")
        self.assertEqual(alerta.sincronizacion, sincronizacion)
        self.dispositivo.refresh_from_db()
        self.assertEqual(self.dispositivo.ultima_sincronizacion, AHORA)

    def test_reenviar_no_duplica_pero_si_confirma(self):
        self.enviar([evento(1)])
        resultado = self.enviar([evento(1)])
        self.assertEqual(resultado["accepted"], ["7-1"])
        self.assertEqual((resultado["nuevos"], resultado["duplicados"]), (0, 1))
        self.assertEqual(Alerta.objects.count(), 1)
        self.assertEqual(Sincronizacion.objects.count(), 2)

    def test_repetido_dentro_del_mismo_envio(self):
        resultado = self.enviar([evento(1), evento(1)])
        self.assertEqual(resultado["accepted"], ["7-1"])
        self.assertEqual((resultado["nuevos"], resultado["duplicados"]), (1, 1))
        self.assertEqual(Alerta.objects.count(), 1)

    def test_envio_vacio_registra_actividad(self):
        resultado = self.enviar([])
        self.assertEqual(resultado["accepted"], [])
        self.assertEqual(Sincronizacion.objects.count(), 1)

    def test_hora_con_epoch_propio(self):
        propio = EPOCH - 3600
        self.enviar([evento(1, e=propio)])
        alerta = Alerta.objects.get(id_evento="7-1")
        self.assertEqual(alerta.ocurrida_en, AHORA - timedelta(hours=1))
        self.assertTrue(alerta.hora_exacta)

    def test_hora_derivada_del_envio(self):
        self.enviar([evento(1, t=50000)], up=60000)
        alerta = Alerta.objects.get(id_evento="7-1")
        self.assertEqual(alerta.ocurrida_en, AHORA - timedelta(seconds=10))
        self.assertTrue(alerta.hora_exacta)

    def test_hora_aproximada_si_el_evento_es_de_otro_arranque(self):
        self.enviar([evento(1, boot=6, t=50000)], boot=7)
        alerta = Alerta.objects.get(id_evento="6-1")
        self.assertEqual(alerta.ocurrida_en, AHORA)
        self.assertFalse(alerta.hora_exacta)

    def test_hora_aproximada_sin_hora_en_el_dispositivo(self):
        self.enviar([evento(1, t=50000)], epoch=0)
        alerta = Alerta.objects.get(id_evento="7-1")
        self.assertEqual(alerta.ocurrida_en, AHORA)
        self.assertFalse(alerta.hora_exacta)

    def test_epoch_en_el_futuro_se_ignora(self):
        self.enviar([evento(1, e=EPOCH + 86400, t=999999)], up=60000)
        alerta = Alerta.objects.get(id_evento="7-1")
        self.assertEqual(alerta.ocurrida_en, AHORA)
        self.assertFalse(alerta.hora_exacta)

    def test_descarta_pero_confirma_lo_que_nunca_sera_valido(self):
        resultado = self.enviar([evento(1, tipo="zzz"), evento(2, sev=7), evento(3)])
        self.assertEqual(resultado["accepted"], ["7-1", "7-2", "7-3"])
        self.assertEqual((resultado["nuevos"], resultado["descartados"]), (1, 2))
        self.assertEqual(list(Alerta.objects.values_list("id_evento", flat=True)), ["7-3"])

    def test_sin_id_valido_no_se_confirma(self):
        resultado = self.enviar([{"k": "ect", "s": 1}, {"id": "abc", "k": "ect", "s": 1}, "texto", evento(1)])
        self.assertEqual(resultado["accepted"], ["7-1"])
        self.assertEqual(resultado["descartados"], 3)

    def test_valores_y_codigo(self):
        self.enviar(
            [
                evento(1, tipo="ff", sev=0, codigo='P0"17<1', v=(2500, None, "x", 9)),
                evento(2, tipo="dtc", sev=1, codigo="ABCDEFGHIJ", v=()),
                evento(3, v=(float("nan"),)),
            ]
        )
        ff = Alerta.objects.get(id_evento="7-1")
        self.assertEqual(ff.codigo, "P0171")
        self.assertEqual((ff.valor_1, ff.valor_2, ff.valor_3), (2500.0, None, None))
        largo = Alerta.objects.get(id_evento="7-2")
        self.assertEqual(largo.codigo, "ABCDEFGH")
        self.assertIsNone(largo.valor_1)
        self.assertIsNone(Alerta.objects.get(id_evento="7-3").valor_1)

    def test_formato_invalido(self):
        for carga_mala in ([], "hola", {"boot": 1}, {"events": "x"}):
            with self.assertRaises(ErrorIngesta) as contexto:
                procesar_sincronizacion(self.dispositivo, carga_mala, ahora=AHORA)
            self.assertEqual(contexto.exception.codigo, "formato_invalido")
        self.assertEqual(Sincronizacion.objects.count(), 0)

    @override_settings(API_SYNC_MAX_EVENTOS=2)
    def test_demasiados_eventos(self):
        with self.assertRaises(ErrorIngesta) as contexto:
            self.enviar([evento(1), evento(2), evento(3)])
        self.assertEqual(contexto.exception.codigo, "demasiados_eventos")
        self.assertEqual(contexto.exception.estado, 413)
        self.assertEqual(Alerta.objects.count(), 0)

    def test_actualiza_los_datos_del_vehiculo(self):
        self.enviar([evento(1)], vin="1HGBH41JXMN109186", yr=2004, proto="ISO9141-2", mon="ooinoo")
        vehiculo = self.dispositivo.vehiculo
        vehiculo.refresh_from_db()
        self.assertEqual(vehiculo.vin, "1HGBH41JXMN109186")
        self.assertEqual(vehiculo.anio, 2004)
        self.assertEqual(vehiculo.protocolo_obd, "ISO9141-2")
        self.assertEqual(vehiculo.monitores, "ooinoo")

    def test_crea_el_vehiculo_si_faltaba(self):
        Vehiculo.objects.all().delete()
        self.enviar([evento(1)])
        self.assertEqual(Vehiculo.objects.filter(dispositivo=self.dispositivo, activo=True).count(), 1)
        self.assertIsNotNone(Alerta.objects.get(id_evento="7-1").vehiculo)
