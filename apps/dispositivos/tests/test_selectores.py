from django.test import TestCase
from django.utils import timezone

from apps.dispositivos.models import Dispositivo, EstadoDispositivo
from apps.dispositivos.selectors import dispositivos as selector
from apps.dispositivos.services import dispositivos as servicio
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.usuarios.tests.utiles import crear_cliente, crear_operador


class SelectoresTests(TestCase):
    def setUp(self):
        self.lote, tarjetas = crear_tarjetas(4)
        self.cliente = crear_cliente().cliente
        (s1, c1), (s2, _), (s3, _), (s4, _) = tarjetas
        servicio.vincular_dispositivo(serial=s1, codigo=c1, cliente=self.cliente)
        servicio.bloquear(Dispositivo.objects.get(serial=s2).pk, crear_operador(), "Prueba")
        Dispositivo.objects.filter(serial=s3).update(ultima_sincronizacion=timezone.now())
        self.s1, self.s2, self.s3, self.s4 = s1, s2, s3, s4

    def test_resumen(self):
        resumen = selector.resumen_dispositivos()
        self.assertEqual(resumen["total"], 4)
        self.assertEqual(resumen["vinculados"], 1)
        self.assertEqual(resumen["bloqueados"], 1)
        self.assertEqual(resumen["disponibles"], 2)
        self.assertEqual(resumen["activos_24h"], 1)

    def test_filtro_por_estado(self):
        def seriales(estado):
            return set(selector.dispositivos_para_panel(estado=estado).values_list("serial", flat=True))

        self.assertEqual(seriales(EstadoDispositivo.VINCULADO), {self.s1})
        self.assertEqual(seriales(EstadoDispositivo.BLOQUEADO), {self.s2})
        self.assertEqual(seriales(EstadoDispositivo.DISPONIBLE), {self.s3, self.s4})

    def test_busqueda_por_serial_y_por_cliente(self):
        self.assertEqual(selector.dispositivos_para_panel(busqueda=self.s4.lower()).count(), 1)
        self.assertEqual(selector.dispositivos_para_panel(busqueda="cliente@example.com").count(), 1)
        self.assertEqual(selector.dispositivos_para_panel(busqueda="Carla").count(), 1)
        self.assertEqual(selector.dispositivos_para_panel(busqueda="no existe").count(), 0)

    def test_filtro_por_lote(self):
        self.assertEqual(selector.dispositivos_para_panel(lote=self.lote).count(), 4)

    def test_eventos(self):
        dispositivo = Dispositivo.objects.get(serial=self.s1)
        tipos = [e.tipo for e in selector.eventos_de(dispositivo)]
        self.assertEqual(tipos[0], "VINCULADO")
        self.assertEqual(tipos[-1], "GENERADO")
