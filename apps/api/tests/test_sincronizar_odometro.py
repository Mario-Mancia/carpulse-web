import json

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.telemetria.models import Alerta, Sincronizacion
from apps.telemetria.tests.utiles import carga, cliente_con_dispositivo, evento


class SincronizarKilometrajeYCombustibleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.url = reverse("api:sincronizar")
        _, self.dispositivo, self.codigo = cliente_con_dispositivo()

    def enviar(self, datos):
        return self.client.post(
            self.url,
            data=json.dumps(datos),
            content_type="application/json",
            HTTP_X_DEVICE_SERIAL=self.dispositivo.serial,
            HTTP_X_DEVICE_CODE=self.codigo,
        )

    def test_envio_corto_con_kilometraje_como_el_del_firmware(self):
        datos = carga([], serial=self.dispositivo.serial)
        datos["odo"] = 152340
        respuesta = self.enviar(datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["accepted"], [])
        self.dispositivo.vehiculo.refresh_from_db()
        self.assertEqual(self.dispositivo.vehiculo.odometro_km, 152340)
        self.assertEqual(Sincronizacion.objects.count(), 1)

    def test_alerta_de_combustible_y_kilometraje_en_el_mismo_envio(self):
        datos = carga([evento(1, tipo="fuel", sev=1, v=(14.0,))], serial=self.dispositivo.serial)
        datos["odo"] = 99000
        respuesta = self.enviar(datos)
        self.assertEqual(respuesta.json()["accepted"], ["7-1"])
        self.assertEqual(Alerta.objects.get().tipo, "fuel")
        self.dispositivo.vehiculo.refresh_from_db()
        self.assertEqual(self.dispositivo.vehiculo.odometro_km, 99000)

    def test_un_firmware_viejo_sin_odo_sigue_funcionando(self):
        respuesta = self.enviar(carga([evento(1)], serial=self.dispositivo.serial))
        self.assertEqual(respuesta.status_code, 200)
        self.dispositivo.vehiculo.refresh_from_db()
        self.assertIsNone(self.dispositivo.vehiculo.odometro_km)
