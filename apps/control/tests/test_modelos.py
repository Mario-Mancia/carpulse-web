from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.control.models import KM_MAXIMO, Mantenimiento, Recarga, Recordatorio, TipoMantenimiento
from apps.control.tests.utiles import vehiculo_de_prueba


class MantenimientoModeloTests(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()
        self.hoy = timezone.localdate()

    def crear(self, **cambios):
        datos = {"vehiculo": self.vehiculo, "tipo": "aceite", "fecha": self.hoy, "kilometraje": 10000}
        datos.update(cambios)
        return Mantenimiento(**datos).save()

    def test_valido_y_texto(self):
        self.crear(costo=Decimal("45.50"), taller="  Taller Central ")
        m = Mantenimiento.objects.get()
        self.assertEqual(m.taller, "Taller Central")
        self.assertIn("Cambio de aceite", str(m))

    def test_textos_vacios_quedan_nulos(self):
        self.crear(taller="   ", notas="")
        m = Mantenimiento.objects.get()
        self.assertIsNone(m.taller)
        self.assertIsNone(m.notas)

    def test_fecha_futura(self):
        with self.assertRaises(ValidationError):
            self.crear(fecha=self.hoy + timedelta(days=3))
        self.crear(fecha=self.hoy - timedelta(days=400))  # el pasado sí

    def test_valores_fuera_de_rango(self):
        for cambios in ({"kilometraje": KM_MAXIMO + 1}, {"costo": Decimal("-1")}, {"tipo": "inventado"}):
            with self.assertRaises(ValidationError, msg=cambios):
                self.crear(**cambios)
        self.assertEqual(Mantenimiento.objects.count(), 0)


class RecargaModeloTests(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()

    def crear(self, **cambios):
        datos = {"vehiculo": self.vehiculo, "fecha": timezone.localdate(), "kilometraje": 5000, "litros": Decimal("30")}
        datos.update(cambios)
        return Recarga(**datos).save()

    def test_valida_y_por_defecto_tanque_lleno(self):
        self.crear()
        recarga = Recarga.objects.get()
        self.assertTrue(recarga.tanque_lleno)
        self.assertIn("Recarga del", str(recarga))

    def test_litros_invalidos(self):
        for litros in (Decimal("0"), Decimal("-5"), Decimal("2001")):
            with self.assertRaises(ValidationError, msg=litros):
                self.crear(litros=litros)

    def test_costo_negativo_y_fecha_futura(self):
        with self.assertRaises(ValidationError):
            self.crear(costo=Decimal("-1"))
        with self.assertRaises(ValidationError):
            self.crear(fecha=timezone.localdate() + timedelta(days=5))


class RecordatorioModeloTests(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()

    def crear(self, **cambios):
        datos = {"vehiculo": self.vehiculo, "tipo": "aceite", "cada_km": 5000, "cada_dias": 180}
        datos.update(cambios)
        return Recordatorio(**datos).save()

    def test_valido(self):
        self.crear()
        self.assertEqual(str(Recordatorio.objects.get()), TipoMantenimiento.ACEITE.label)
        self.crear(tipo="bateria", cada_km=None)
        self.crear(tipo="frenos", cada_dias=None)

    def test_necesita_algun_intervalo(self):
        with self.assertRaises(ValidationError):
            self.crear(cada_km=None, cada_dias=None)

    def test_intervalos_fuera_de_rango(self):
        for cambios in ({"cada_km": 50}, {"cada_km": 300000}, {"cada_dias": 0}, {"cada_dias": 4000}):
            with self.assertRaises(ValidationError, msg=cambios):
                self.crear(**cambios)

    def test_uno_por_servicio_y_vehiculo(self):
        self.crear()
        with self.assertRaises((ValidationError, IntegrityError)), transaction.atomic():
            self.crear(cada_km=8000)
        self.assertEqual(Recordatorio.objects.count(), 1)
