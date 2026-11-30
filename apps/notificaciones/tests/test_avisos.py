from datetime import datetime, timezone as zona
from unittest import mock

from django.test import TestCase

from apps.dispositivos.models import Dispositivo
from apps.dispositivos.services import dispositivos as servicio_dispositivos
from apps.notificaciones.models import Nivel, Notificacion, TipoNotificacion
from apps.notificaciones.services import avisos
from apps.telemetria.models import Alerta
from apps.telemetria.services.ingesta import procesar_sincronizacion
from apps.telemetria.tests.utiles import carga, cliente_con_dispositivo, evento
from apps.usuarios.tests.utiles import crear_administrador, crear_operador

AHORA = datetime(2026, 11, 29, 12, 0, tzinfo=zona.utc)
EPOCH = int(AHORA.timestamp())


class AlertasNuevasTests(TestCase):
    def setUp(self):
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()

    def enviar(self, eventos, **extra):
        extra.setdefault("epoch", EPOCH)
        return procesar_sincronizacion(self.dispositivo, carga(eventos, **extra), ip="127.0.0.1", ahora=AHORA)

    def test_una_alerta_critica_avisa_y_pide_correo(self):
        self.enviar([evento(1, sev=2)])
        n = Notificacion.objects.get(usuario=self.usuario)
        self.assertEqual((n.tipo, n.nivel), (TipoNotificacion.ALERTA, Nivel.CRITICO))
        self.assertIn("Alerta crítica", n.titulo)
        self.assertIn(self.dispositivo.vehiculo.alias, n.titulo)
        self.assertEqual(n.enlace, f"/cliente/vehiculos/{self.dispositivo.vehiculo.pk}/alertas/")
        self.assertTrue(n.correo_pendiente)
        self.assertEqual(n.vehiculo, self.dispositivo.vehiculo)

    def test_una_advertencia_avisa_sin_correo(self):
        self.enviar([evento(1, tipo="volt", sev=1, v=(15.2,))])
        n = Notificacion.objects.get(usuario=self.usuario)
        self.assertEqual(n.nivel, Nivel.AVISO)
        self.assertFalse(n.correo_pendiente)

    def test_lo_informativo_no_avisa(self):
        self.enviar([evento(1, sev=0)])
        self.assertEqual(Notificacion.objects.count(), 0)

    def test_agrupa_por_tipo_y_severidad(self):
        self.enviar([evento(1), evento(2), evento(3, tipo="volt", sev=1, v=(15.2,))])
        self.assertEqual(Notificacion.objects.filter(usuario=self.usuario).count(), 2)
        critica = Notificacion.objects.get(nivel=Nivel.CRITICO)
        self.assertIn("2 avisos nuevos", critica.mensaje)

    def test_reenviar_lo_mismo_no_repite_el_aviso(self):
        self.enviar([evento(1)])
        self.enviar([evento(1)])
        self.assertEqual(Notificacion.objects.count(), 1)

    def test_sin_correo_si_la_persona_lo_desactivo(self):
        cliente = self.usuario.cliente
        cliente.notificar_correo = False
        cliente.save()
        self.enviar([evento(1)])
        self.assertFalse(Notificacion.objects.get().correo_pendiente)

    def test_un_fallo_de_avisos_no_rompe_la_sincronizacion(self):
        with mock.patch("apps.notificaciones.services.avisos.crear", side_effect=RuntimeError("boom")):
            with self.assertLogs("apps.notificaciones.services.avisos", level="ERROR"):
                resultado = self.enviar([evento(1)])
        self.assertEqual(resultado["accepted"], ["7-1"])
        self.assertEqual(Alerta.objects.filter(dispositivo=self.dispositivo).count(), 1)
        self.assertEqual(Notificacion.objects.count(), 0)


class DispositivoTests(TestCase):
    def setUp(self):
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()
        self.operador = crear_operador()

    def test_bloquear_avisa_al_cliente(self):
        servicio_dispositivos.bloquear(self.dispositivo.pk, self.operador, "Sospecha de clonación")
        n = Notificacion.objects.get(usuario=self.usuario)
        self.assertEqual(n.tipo, TipoNotificacion.DISPOSITIVO)
        self.assertIn("bloqueado", n.titulo)
        self.assertIn("Sospecha de clonación", n.mensaje)
        self.assertTrue(n.correo_pendiente)

    def test_desbloquear_avisa_sin_correo(self):
        servicio_dispositivos.bloquear(self.dispositivo.pk, self.operador, "Prueba")
        servicio_dispositivos.desbloquear(self.dispositivo.pk, self.operador)
        n = Notificacion.objects.filter(usuario=self.usuario, nivel=Nivel.INFO).get()
        self.assertIn("desbloqueado", n.titulo)
        self.assertFalse(n.correo_pendiente)

    def test_desvincular_avisa_al_cliente_anterior(self):
        servicio_dispositivos.desvincular(self.dispositivo.pk, crear_administrador(), "Devuelto")
        n = Notificacion.objects.get(usuario=self.usuario)
        self.assertIn("desvinculó", n.titulo)
        self.assertEqual(Dispositivo.objects.get(pk=self.dispositivo.pk).cliente_id, None)

    def test_bloquear_sin_cliente_no_avisa_a_nadie(self):
        from apps.telemetria.tests.utiles import tarjetas_nuevas

        serial, _ = tarjetas_nuevas(1)[0]
        libre = Dispositivo.objects.get(serial=serial)
        self.assertIsNone(avisos.avisar_bloqueo(libre, "Prueba"))
        self.assertEqual(Notificacion.objects.count(), 0)

    def test_un_fallo_de_avisos_no_impide_bloquear(self):
        with mock.patch("apps.notificaciones.services.avisos.crear", side_effect=RuntimeError("boom")):
            with self.assertLogs("apps.notificaciones.services.avisos", level="ERROR"):
                servicio_dispositivos.bloquear(self.dispositivo.pk, self.operador, "Prueba")
        self.assertTrue(Dispositivo.objects.get(pk=self.dispositivo.pk).bloqueado)
