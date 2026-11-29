from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.dispositivos.models import Dispositivo, EstadoDispositivo
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.usuarios.tests.utiles import crear_cliente


class DispositivoModeloTests(TestCase):
    def setUp(self):
        self.lote, tarjetas = crear_tarjetas(1)
        self.dispositivo = Dispositivo.objects.get(serial=tarjetas[0][0])

    def test_estado_deducido(self):
        self.assertEqual(self.dispositivo.estado, EstadoDispositivo.DISPONIBLE)
        cliente = crear_cliente().cliente
        self.dispositivo.cliente = cliente
        self.dispositivo.vinculado_en = timezone.now()
        self.dispositivo.save()
        self.assertEqual(self.dispositivo.estado, EstadoDispositivo.VINCULADO)
        self.assertEqual(self.dispositivo.estado_etiqueta, "Vinculado")
        self.dispositivo.bloqueado = True
        self.dispositivo.bloqueado_motivo = "Prueba"
        self.dispositivo.bloqueado_en = timezone.now()
        self.dispositivo.save()
        self.assertEqual(self.dispositivo.estado, EstadoDispositivo.BLOQUEADO)

    def test_cliente_y_fecha_van_juntos(self):
        self.dispositivo.cliente = crear_cliente().cliente
        with self.assertRaises(ValidationError):
            self.dispositivo.save()
        self.dispositivo.cliente = None
        self.dispositivo.vinculado_en = timezone.now()
        with self.assertRaises(ValidationError):
            self.dispositivo.save()

    def test_serial_se_guarda_en_mayusculas(self):
        self.dispositivo.serial = "cp-prueba01"
        self.dispositivo.save()
        self.dispositivo.refresh_from_db()
        self.assertEqual(self.dispositivo.serial, "CP-PRUEBA01")

    def test_desbloqueado_limpia_motivo(self):
        self.dispositivo.bloqueado = True
        self.dispositivo.bloqueado_motivo = "Robo"
        self.dispositivo.bloqueado_en = timezone.now()
        self.dispositivo.save()
        self.dispositivo.bloqueado = False
        self.dispositivo.save()
        self.dispositivo.refresh_from_db()
        self.assertIsNone(self.dispositivo.bloqueado_motivo)
        self.assertIsNone(self.dispositivo.bloqueado_en)

    def test_serial_unico(self):
        otro = Dispositivo(serial=self.dispositivo.serial, codigo_hash="x" * 64, lote=self.lote)
        with self.assertRaises(ValidationError):
            otro.save()
