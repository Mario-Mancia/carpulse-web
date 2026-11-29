from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.services import registros
from apps.control.services.registros import ErrorControl
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.vehiculos.models import Vehiculo


def datos_servicio(**cambios):
    datos = {"tipo": "aceite", "fecha": timezone.localdate(), "kilometraje": 10000, "costo": Decimal("40"), "taller": None, "notas": None}
    datos.update(cambios)
    return datos


class MantenimientoServicioTests(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()

    def test_crear_actualizar_eliminar(self):
        servicio = registros.crear_mantenimiento(self.vehiculo, datos_servicio())
        self.assertEqual((servicio.vehiculo, servicio.kilometraje), (self.vehiculo, 10000))
        registros.actualizar_mantenimiento(servicio, datos_servicio(tipo="frenos", kilometraje=10500))
        servicio.refresh_from_db()
        self.assertEqual((servicio.tipo, servicio.kilometraje), ("frenos", 10500))
        registros.eliminar_mantenimiento(servicio)
        self.assertFalse(Mantenimiento.objects.exists())

    def test_no_se_puede_cambiar_de_vehiculo_por_los_datos(self):
        _, otro = vehiculo_de_prueba("otro@example.com")
        servicio = registros.crear_mantenimiento(self.vehiculo, datos_servicio(vehiculo=otro))
        self.assertEqual(servicio.vehiculo, self.vehiculo)
        registros.actualizar_mantenimiento(servicio, datos_servicio(vehiculo=otro))
        servicio.refresh_from_db()
        self.assertEqual(servicio.vehiculo, self.vehiculo)

    def test_vehiculo_archivado(self):
        servicio = registros.crear_mantenimiento(self.vehiculo, datos_servicio())
        Vehiculo.objects.filter(pk=self.vehiculo.pk).update(activo=False, dispositivo=None)
        archivado = Vehiculo.objects.get(pk=self.vehiculo.pk)
        with self.assertRaises(ErrorControl):
            registros.crear_mantenimiento(archivado, datos_servicio())
        servicio.refresh_from_db()
        with self.assertRaises(ErrorControl):
            registros.eliminar_mantenimiento(Mantenimiento.objects.select_related("vehiculo").get(pk=servicio.pk))
        self.assertEqual(Mantenimiento.objects.count(), 1)

    def test_limite_por_vehiculo(self):
        with mock.patch.object(registros, "MAX_REGISTROS", 2):
            registros.crear_mantenimiento(self.vehiculo, datos_servicio())
            registros.crear_mantenimiento(self.vehiculo, datos_servicio(kilometraje=11000))
            with self.assertRaises(ErrorControl):
                registros.crear_mantenimiento(self.vehiculo, datos_servicio(kilometraje=12000))
        self.assertEqual(Mantenimiento.objects.count(), 2)


class RecargaServicioTests(TestCase):
    def test_crear_actualizar_eliminar(self):
        _, vehiculo = vehiculo_de_prueba()
        datos = {"fecha": timezone.localdate(), "kilometraje": 5000, "litros": Decimal("30.00"), "costo": None, "tanque_lleno": True}
        recarga = registros.crear_recarga(vehiculo, datos)
        registros.actualizar_recarga(recarga, {**datos, "litros": Decimal("32.50"), "tanque_lleno": False})
        recarga.refresh_from_db()
        self.assertEqual((recarga.litros, recarga.tanque_lleno), (Decimal("32.50"), False))
        registros.eliminar_recarga(recarga)
        self.assertFalse(Recarga.objects.exists())


class RecordatorioServicioTests(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()

    def test_crear_y_repetido(self):
        registros.crear_recordatorio(self.vehiculo, {"tipo": "aceite", "cada_km": 5000, "cada_dias": 180, "activo": True})
        with self.assertRaises(ErrorControl):
            registros.crear_recordatorio(self.vehiculo, {"tipo": "aceite", "cada_km": 8000, "cada_dias": None, "activo": True})
        self.assertEqual(Recordatorio.objects.count(), 1)

    def test_actualizar(self):
        a = registros.crear_recordatorio(self.vehiculo, {"tipo": "aceite", "cada_km": 5000, "cada_dias": None, "activo": True})
        b = registros.crear_recordatorio(self.vehiculo, {"tipo": "frenos", "cada_km": 20000, "cada_dias": None, "activo": True})
        registros.actualizar_recordatorio(a, {"tipo": "aceite", "cada_km": 7000, "cada_dias": None, "activo": False})
        a.refresh_from_db()
        self.assertEqual((a.cada_km, a.activo), (7000, False))
        with self.assertRaises(ErrorControl):
            registros.actualizar_recordatorio(b, {"tipo": "aceite", "cada_km": 1000, "cada_dias": None, "activo": True})
        b.refresh_from_db()
        self.assertEqual(b.tipo, "frenos")

    def test_plan_sugerido_es_idempotente(self):
        registros.crear_recordatorio(self.vehiculo, {"tipo": "aceite", "cada_km": 3000, "cada_dias": None, "activo": True})
        self.assertEqual(registros.cargar_plan_sugerido(self.vehiculo), len(registros.PLAN_SUGERIDO) - 1)
        self.assertEqual(registros.cargar_plan_sugerido(self.vehiculo), 0)
        self.assertEqual(Recordatorio.objects.get(vehiculo=self.vehiculo, tipo="aceite").cada_km, 3000)  # respeta el suyo
        self.assertEqual(Recordatorio.objects.count(), len(registros.PLAN_SUGERIDO))

    def test_eliminar(self):
        r = registros.crear_recordatorio(self.vehiculo, {"tipo": "aceite", "cada_km": 3000, "cada_dias": None, "activo": True})
        registros.eliminar_recordatorio(r)
        self.assertFalse(Recordatorio.objects.exists())
