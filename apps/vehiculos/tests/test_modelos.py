from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.telemetria.tests.utiles import cliente_con_dispositivo
from apps.vehiculos.models import Vehiculo


class VehiculoModeloTests(TestCase):
    def setUp(self):
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = self.dispositivo.vehiculo

    def test_se_crea_con_alias_por_defecto(self):
        self.assertEqual(self.vehiculo.alias, "Vehículo 1")
        self.assertTrue(self.vehiculo.activo)
        self.assertEqual(self.vehiculo.cliente, self.usuario.cliente)

    def test_normaliza_placa_y_vin_y_opcionales(self):
        self.vehiculo.placa = "abc-123"
        self.vehiculo.vin = "1hgbh41jxmn109186"
        self.vehiculo.marca = "   "
        self.vehiculo.save()
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.placa, "ABC-123")
        self.assertEqual(self.vehiculo.vin, "1HGBH41JXMN109186")
        self.assertIsNone(self.vehiculo.marca)

    def test_validaciones(self):
        for campo, valor in (("anio", 1900), ("anio", 2100), ("placa", "!!"), ("vin", "123"), ("vin", "1HGBH41JXMN10918O")):
            vehiculo = Vehiculo.objects.get(pk=self.vehiculo.pk)
            setattr(vehiculo, campo, valor)
            with self.assertRaises(ValidationError, msg=f"{campo}={valor}"):
                vehiculo.save()

    def test_alias_obligatorio(self):
        self.vehiculo.alias = "   "
        with self.assertRaises(ValidationError):
            self.vehiculo.save()

    def test_un_vehiculo_por_dispositivo(self):
        with self.assertRaises(ValidationError):
            Vehiculo.objects.create(cliente=self.usuario.cliente, dispositivo=self.dispositivo, alias="Otro")

    def test_activo_exige_dispositivo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Vehiculo.objects.filter(pk=self.vehiculo.pk).update(dispositivo=None)

    def test_descripcion(self):
        self.assertEqual(self.vehiculo.descripcion, "")
        self.vehiculo.marca, self.vehiculo.modelo, self.vehiculo.anio = "Toyota", "Corolla", 2004
        self.assertEqual(self.vehiculo.descripcion, "Toyota Corolla 2004")
