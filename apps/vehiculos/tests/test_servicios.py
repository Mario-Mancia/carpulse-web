from django.test import TestCase

from apps.dispositivos.models import Dispositivo
from apps.dispositivos.services.dispositivos import desvincular, vincular_dispositivo
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta, tarjetas_nuevas
from apps.usuarios.tests.utiles import crear_administrador, crear_cliente
from apps.vehiculos.models import Vehiculo
from apps.vehiculos.presentacion import monitores_legibles
from apps.vehiculos.selectors.vehiculos import vehiculo_de, vehiculos_de
from apps.vehiculos.services import vehiculos as servicio
from apps.vehiculos.services.vehiculos import ErrorVehiculos


class CrearVehiculoTests(TestCase):
    def test_vincular_crea_el_vehiculo(self):
        usuario, dispositivo, _ = cliente_con_dispositivo()
        self.assertEqual(Vehiculo.objects.filter(cliente=usuario.cliente, activo=True).count(), 1)
        self.assertEqual(dispositivo.vehiculo.alias, "Vehículo 1")

    def test_es_idempotente_y_numera_los_siguientes(self):
        usuario, dispositivo, _ = cliente_con_dispositivo()
        self.assertEqual(servicio.crear_para_dispositivo(dispositivo), dispositivo.vehiculo)
        serial, codigo = tarjetas_nuevas(1)[0]
        segundo = vincular_dispositivo(serial=serial, codigo=codigo, cliente=usuario.cliente)
        self.assertEqual(segundo.vehiculo.alias, "Vehículo 2")
        self.assertEqual(Vehiculo.objects.filter(cliente=usuario.cliente).count(), 2)

    def test_dispositivo_sin_cliente(self):
        serial, _ = tarjetas_nuevas(1)[0]
        with self.assertRaises(ErrorVehiculos):
            servicio.crear_para_dispositivo(Dispositivo.objects.get(serial=serial))

    def test_asegurar_vehiculos_rellena_los_que_faltan(self):
        usuario, dispositivo, _ = cliente_con_dispositivo()
        Vehiculo.objects.all().delete()
        servicio.asegurar_vehiculos(usuario.cliente)
        servicio.asegurar_vehiculos(usuario.cliente)
        self.assertEqual(Vehiculo.objects.filter(cliente=usuario.cliente).count(), 1)


class DesvincularVehiculoTests(TestCase):
    def test_desvincular_archiva_y_el_nuevo_dueno_recibe_otro(self):
        usuario, dispositivo, codigo = cliente_con_dispositivo()
        viejo = dispositivo.vehiculo
        alerta = crear_alerta(dispositivo)

        desvincular(dispositivo.pk, crear_administrador(correo="otro-admin@example.com", codigo="EMP-777"))
        viejo.refresh_from_db()
        self.assertFalse(viejo.activo)
        self.assertIsNone(viejo.dispositivo)
        self.assertFalse(vehiculos_de(usuario.cliente).exists())

        nuevo_cliente = crear_cliente("nuevo@example.com")
        vincular_dispositivo(serial=dispositivo.serial, codigo=codigo, cliente=nuevo_cliente.cliente)
        nuevo = Vehiculo.objects.get(cliente=nuevo_cliente.cliente, activo=True)
        self.assertNotEqual(nuevo.pk, viejo.pk)
        alerta.refresh_from_db()
        self.assertEqual(alerta.vehiculo_id, viejo.pk)  # el historial se queda con el dueño anterior


class AplicarReporteTests(TestCase):
    def setUp(self):
        _, self.dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = self.dispositivo.vehiculo

    def test_guarda_lo_valido(self):
        cambio = servicio.aplicar_reporte(
            self.vehiculo, vin="1hgbh41jxmn109186", anio=2004, protocolo="ISO 9141-2", monitores="ooinoo"
        )
        self.assertTrue(cambio)
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.vin, "1HGBH41JXMN109186")
        self.assertEqual(self.vehiculo.anio, 2004)
        self.assertEqual(self.vehiculo.protocolo_obd, "ISO 9141-2")
        self.assertEqual(self.vehiculo.monitores, "ooinoo")
        self.assertIsNotNone(self.vehiculo.monitores_en)

    def test_ignora_lo_invalido(self):
        cambio = servicio.aplicar_reporte(self.vehiculo, vin="123", anio=1800, protocolo="", monitores="xxxxxx")
        self.assertFalse(cambio)
        self.vehiculo.refresh_from_db()
        self.assertIsNone(self.vehiculo.vin)
        self.assertIsNone(self.vehiculo.anio)
        self.assertEqual(self.vehiculo.monitores, "")

    def test_no_pisa_el_anio_del_cliente(self):
        self.vehiculo.anio = 2001
        self.vehiculo.save()
        servicio.aplicar_reporte(self.vehiculo, anio=2005)
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.anio, 2001)

    def test_sin_cambios_no_guarda(self):
        servicio.aplicar_reporte(self.vehiculo, vin="1HGBH41JXMN109186")
        self.assertFalse(servicio.aplicar_reporte(self.vehiculo, vin="1HGBH41JXMN109186"))


class SelectoresYPresentacionTests(TestCase):
    def test_vehiculo_de_nunca_devuelve_el_de_otro(self):
        _, disp_a, _ = cliente_con_dispositivo("a@example.com")
        usuario_b, _, _ = cliente_con_dispositivo("b@example.com")
        self.assertIsNone(vehiculo_de(usuario_b.cliente, disp_a.vehiculo.pk))
        self.assertEqual(vehiculo_de(disp_a.cliente, disp_a.vehiculo.pk), disp_a.vehiculo)

    def test_monitores_legibles(self):
        filas = monitores_legibles("oinnoo")
        self.assertEqual(len(filas), 6)
        self.assertEqual(filas[0], ("Fallos de encendido", "Completo", "o"))
        self.assertEqual(filas[1][1], "Incompleto")
        self.assertEqual(filas[2][1], "No disponible")
        self.assertEqual(monitores_legibles(""), [])
        self.assertEqual(monitores_legibles("oo"), [])
