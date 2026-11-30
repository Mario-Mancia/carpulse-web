from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.control.models import Mantenimiento, Recordatorio
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.notificaciones.models import Nivel, Notificacion, TipoNotificacion
from apps.notificaciones.services import recordatorios


class RecordatoriosTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.hoy = timezone.localdate()

    def recordatorio(self, tipo="aceite", dias_atras=None, cada_dias=180, activo=True):
        r = Recordatorio.objects.create(vehiculo=self.vehiculo, tipo=tipo, cada_dias=cada_dias, activo=activo)
        if dias_atras is not None:
            Mantenimiento.objects.create(
                vehiculo=self.vehiculo, tipo=tipo, fecha=self.hoy - timedelta(days=dias_atras), kilometraje=1000
            )
        return r

    def test_vencido_avisa_con_correo(self):
        self.recordatorio(dias_atras=200)
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 1)
        n = Notificacion.objects.get()
        self.assertEqual((n.tipo, n.nivel), (TipoNotificacion.RECORDATORIO, Nivel.AVISO))
        self.assertIn("vencido", n.titulo)
        self.assertIn(self.vehiculo.alias, n.mensaje)
        self.assertEqual(n.enlace, f"/cliente/vehiculos/{self.vehiculo.pk}/control/recordatorios/")
        self.assertTrue(n.correo_pendiente)

    def test_proximo_avisa_sin_correo(self):
        self.recordatorio(dias_atras=175)
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 1)
        n = Notificacion.objects.get()
        self.assertEqual(n.nivel, Nivel.INFO)
        self.assertIn("próximo", n.titulo)
        self.assertFalse(n.correo_pendiente)

    def test_al_dia_sin_registro_y_pausado_no_avisan(self):
        self.recordatorio("aceite", dias_atras=10)
        self.recordatorio("frenos")
        self.recordatorio("llantas", dias_atras=400, activo=False)
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 0)

    def test_no_repite_mientras_el_estado_sea_el_mismo(self):
        self.recordatorio(dias_atras=200)
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 1)
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 0)

    def test_avisa_de_nuevo_si_pasa_de_proximo_a_vencido(self):
        self.recordatorio(dias_atras=175)
        recordatorios.revisar_vehiculo(self.vehiculo)
        Mantenimiento.objects.filter(vehiculo=self.vehiculo).update(fecha=self.hoy - timedelta(days=200))
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 1)
        self.assertEqual(Notificacion.objects.count(), 2)

    def test_avisa_de_nuevo_en_el_siguiente_ciclo_tras_hacer_el_servicio(self):
        self.recordatorio(dias_atras=200)
        recordatorios.revisar_vehiculo(self.vehiculo)
        Mantenimiento.objects.create(
            vehiculo=self.vehiculo, tipo="aceite", fecha=self.hoy - timedelta(days=190), kilometraje=2000
        )
        self.assertEqual(recordatorios.revisar_vehiculo(self.vehiculo), 1)

    def test_sin_correo_si_la_persona_lo_desactivo(self):
        cliente = self.usuario.cliente
        cliente.notificar_correo = False
        cliente.save()
        self.recordatorio(dias_atras=200)
        recordatorios.revisar_vehiculo(self.vehiculo)
        self.assertFalse(Notificacion.objects.get().correo_pendiente)

    def test_revisar_si_toca_limita_a_una_vez_cada_ventana(self):
        self.recordatorio(dias_atras=200)
        cliente = self.usuario.cliente
        self.assertEqual(recordatorios.revisar_si_toca(cliente), 1)
        self.assertIsNone(recordatorios.revisar_si_toca(cliente))
        cache.clear()
        self.assertEqual(recordatorios.revisar_si_toca(cliente), 0)

    def test_revisar_todos_solo_vehiculos_activos_con_recordatorio_activo(self):
        self.recordatorio(dias_atras=200)
        _, otro = vehiculo_de_prueba("otro@example.com")
        Recordatorio.objects.create(vehiculo=otro, tipo="aceite", cada_dias=30, activo=False)
        Mantenimiento.objects.create(vehiculo=otro, tipo="aceite", fecha=self.hoy - timedelta(days=90), kilometraje=1)
        self.assertEqual(recordatorios.revisar_todos(), 1)
        self.assertEqual(Notificacion.objects.get().usuario, self.usuario)
