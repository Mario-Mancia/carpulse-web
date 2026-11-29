from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.dispositivos.models import Dispositivo
from apps.telemetria.models import Alerta, Sincronizacion
from apps.telemetria.selectors import alertas as selector
from apps.telemetria.services.mantenimiento import purgar_sincronizaciones
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta


class SelectoresTests(TestCase):
    def setUp(self):
        _, self.dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = self.dispositivo.vehiculo
        ahora = timezone.now()
        crear_alerta(self.dispositivo, 1, severidad=2, tipo="ect")
        crear_alerta(self.dispositivo, 2, severidad=1, tipo="volt")
        crear_alerta(self.dispositivo, 3, severidad=1, tipo="cab")
        crear_alerta(self.dispositivo, 4, severidad=2, tipo="ect", ocurrida_en=ahora - timedelta(days=20))

    def test_filtros(self):
        self.assertEqual(selector.alertas_de_vehiculo(self.vehiculo).count(), 4)
        self.assertEqual(selector.alertas_de_vehiculo(self.vehiculo, severidad="2").count(), 2)
        self.assertEqual(selector.alertas_de_vehiculo(self.vehiculo, tipo="volt").count(), 1)
        self.assertEqual(selector.alertas_de_vehiculo(self.vehiculo, severidad="2", tipo="ect").count(), 2)
        self.assertEqual(selector.alertas_de_vehiculo(self.vehiculo, severidad="x", tipo="nada").count(), 4)
        self.assertEqual(selector.alertas_de_dispositivo(self.dispositivo, severidad="1").count(), 2)

    def test_conteo_por_ventana_de_dias(self):
        self.assertEqual(selector.conteo_de_vehiculo(self.vehiculo, dias=7), {"criticas": 1, "advertencias": 2})
        self.assertEqual(selector.conteo_de_vehiculo(self.vehiculo, dias=30), {"criticas": 2, "advertencias": 2})
        self.assertEqual(selector.conteo_por_vehiculo([self.vehiculo.pk], dias=7)[self.vehiculo.pk]["criticas"], 1)
        self.assertEqual(selector.conteo_por_vehiculo([], dias=7), {})

    def test_actividad_del_dispositivo_solo_cifras(self):
        Sincronizacion.objects.create(dispositivo=self.dispositivo)
        actividad = selector.actividad_de_dispositivo(self.dispositivo, dias=7)
        self.assertEqual(actividad["total"], 3)
        self.assertEqual(actividad["criticas"], 1)
        self.assertEqual(actividad["advertencias"], 2)
        self.assertEqual(actividad["sincronizaciones_24h"], 1)
        self.assertEqual(len(selector.ultimas_sincronizaciones(self.dispositivo)), 1)

    def test_resumen_global(self):
        Sincronizacion.objects.create(dispositivo=self.dispositivo)
        resumen = selector.resumen_actividad()
        self.assertEqual(resumen["sincronizaciones_24h"], 1)
        self.assertEqual(resumen["alertas_24h"], 4)
        self.assertEqual(resumen["criticas_24h"], 2)


class MantenimientoTests(TestCase):
    def test_purga_envios_viejos_y_conserva_las_alertas(self):
        _, dispositivo, _ = cliente_con_dispositivo()
        viejo = Sincronizacion.objects.create(dispositivo=dispositivo)
        reciente = Sincronizacion.objects.create(dispositivo=dispositivo)
        Sincronizacion.objects.filter(pk=viejo.pk).update(recibida_en=timezone.now() - timedelta(days=400))
        alerta = crear_alerta(dispositivo, sincronizacion=viejo)

        self.assertEqual(purgar_sincronizaciones(), 1)
        self.assertEqual(list(Sincronizacion.objects.values_list("pk", flat=True)), [reciente.pk])
        alerta.refresh_from_db()
        self.assertIsNone(alerta.sincronizacion)
        self.assertEqual(Alerta.objects.count(), 1)
        self.assertEqual(Dispositivo.objects.filter(pk=dispositivo.pk).count(), 1)
