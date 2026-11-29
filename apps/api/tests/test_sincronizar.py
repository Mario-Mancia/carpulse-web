import json

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.dispositivos.services.dispositivos import bloquear
from apps.telemetria.models import Alerta, Sincronizacion
from apps.telemetria.tests.utiles import carga, cliente_con_dispositivo, evento, tarjetas_nuevas
from apps.usuarios.tests.utiles import crear_administrador


class SincronizarTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.url = reverse("api:sincronizar")
        self.usuario, self.dispositivo, self.codigo = cliente_con_dispositivo()

    def enviar(self, datos=None, serial=None, codigo=None, cliente=None, crudo=None):
        cliente = cliente or Client()
        cuerpo = crudo if crudo is not None else json.dumps(datos if datos is not None else carga([evento(1)]))
        cabeceras = {}
        serial = self.dispositivo.serial if serial is None else serial
        codigo = self.codigo if codigo is None else codigo
        if serial:
            cabeceras["HTTP_X_DEVICE_SERIAL"] = serial
        if codigo:
            cabeceras["HTTP_X_DEVICE_CODE"] = codigo
        return cliente.post(self.url, data=cuerpo, content_type="application/json", **cabeceras)

    def test_la_ruta_es_la_que_trae_el_firmware(self):
        self.assertEqual(self.url, "/api/v1/device/sync/")

    def test_sincroniza_y_confirma(self):
        respuesta = self.enviar(carga([evento(1), evento(2, tipo="mil", sev=1, v=(120.0,))], serial=self.dispositivo.serial))
        self.assertEqual(respuesta.status_code, 200)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo["accepted"], ["7-1", "7-2"])
        self.assertIsInstance(cuerpo["server_time"], int)
        self.assertEqual(Alerta.objects.count(), 2)
        self.dispositivo.refresh_from_db()
        self.assertIsNotNone(self.dispositivo.ultima_sincronizacion)
        self.assertEqual(Sincronizacion.objects.get().ip, "127.0.0.1")

    def test_reenviar_es_idempotente(self):
        self.enviar()
        respuesta = self.enviar()
        self.assertEqual(respuesta.json()["accepted"], ["7-1"])
        self.assertEqual(Alerta.objects.count(), 1)

    def test_no_pide_csrf(self):
        respuesta = self.enviar(cliente=Client(enforce_csrf_checks=True))
        self.assertEqual(respuesta.status_code, 200)

    def test_solo_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_codigo_con_otro_formato_tambien_vale(self):
        respuesta = self.enviar(codigo=self.codigo.lower().replace("-", ""), serial=self.dispositivo.serial.lower())
        self.assertEqual(respuesta.status_code, 200)

    def test_credenciales_incorrectas_o_faltantes(self):
        for serial, codigo in (("", ""), (self.dispositivo.serial, "AAAA-AAAA-AAAA"), ("CP-NOEXISTE", self.codigo)):
            respuesta = self.enviar(serial=serial, codigo=codigo)
            self.assertEqual(respuesta.status_code, 401, (serial, codigo))
            self.assertEqual(respuesta.json(), {"error": "credenciales_invalidas"})
        self.assertEqual(Alerta.objects.count(), 0)

    def test_dispositivo_bloqueado(self):
        bloquear(self.dispositivo.pk, crear_administrador(correo="otro-admin@example.com", codigo="EMP-777"), "Robo")
        respuesta = self.enviar()
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(respuesta.json(), {"error": "dispositivo_bloqueado"})
        self.assertEqual(Alerta.objects.count(), 0)

    def test_dispositivo_sin_vincular(self):
        serial, codigo = tarjetas_nuevas(1)[0]
        respuesta = self.enviar(serial=serial, codigo=codigo)
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(respuesta.json(), {"error": "dispositivo_sin_vincular"})

    def test_json_invalido_y_formato_invalido(self):
        self.assertEqual(self.enviar(crudo="{no es json").json(), {"error": "json_invalido"})
        self.assertEqual(self.enviar(crudo="[]").status_code, 400)
        self.assertEqual(self.enviar(crudo='{"events": 5}').json(), {"error": "formato_invalido"})

    def test_serial_del_cuerpo_distinto(self):
        respuesta = self.enviar(carga([evento(1)], serial="CP-OTRO0000"))
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(respuesta.json(), {"error": "serial_distinto"})

    @override_settings(API_SYNC_MAX_EVENTOS=1)
    def test_demasiados_eventos(self):
        respuesta = self.enviar(carga([evento(1), evento(2)]))
        self.assertEqual(respuesta.status_code, 413)
        self.assertEqual(respuesta.json(), {"error": "demasiados_eventos"})

    @override_settings(API_SYNC_MAX_BYTES=50)
    def test_cuerpo_demasiado_grande(self):
        respuesta = self.enviar()
        self.assertEqual(respuesta.status_code, 413)
        self.assertEqual(respuesta.json(), {"error": "cuerpo_demasiado_grande"})

    @override_settings(API_SYNC_MAX_FALLOS=3)
    def test_freno_por_intentos_fallidos(self):
        for _ in range(3):
            self.assertEqual(self.enviar(codigo="AAAA-AAAA-AAAA").status_code, 401)
        bloqueada = self.enviar()  # ya ni con la credencial correcta
        self.assertEqual(bloqueada.status_code, 429)
        self.assertEqual(bloqueada.json(), {"error": "demasiados_intentos"})
        self.assertIn("Retry-After", bloqueada)
