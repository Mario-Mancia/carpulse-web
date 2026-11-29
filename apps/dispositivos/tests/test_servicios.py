from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.models import ConfiguracionPlataforma
from apps.dispositivos.models import Dispositivo, EventoDispositivo, EstadoDispositivo, LoteTarjetas, TipoEvento
from apps.dispositivos.services import dispositivos as servicio
from apps.dispositivos.services.dispositivos import ErrorDispositivos
from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.usuarios.tests.utiles import crear_administrador, crear_cliente, crear_operador


class CrearLoteTests(TestCase):
    def test_crea_tarjetas_con_huella_y_evento(self):
        admin = crear_administrador()
        lote, resultado = servicio.crear_lote(nombre="Lote A", cantidad=5, actor=admin, notas="Piloto")
        self.assertEqual(len(resultado), 5)
        self.assertEqual(len({serial for serial, _ in resultado}), 5)
        self.assertEqual(Dispositivo.objects.filter(lote=lote).count(), 5)
        self.assertEqual(EventoDispositivo.objects.filter(tipo=TipoEvento.GENERADO).count(), 5)
        self.assertEqual(lote.creado_por, admin)
        for serial, codigo in resultado:
            self.assertRegex(serial, r"^CP-[A-Z0-9]{8}$")
            dispositivo = Dispositivo.objects.get(serial=serial)
            self.assertNotEqual(dispositivo.codigo_hash, codigo)
            self.assertNotIn(codigo.replace("-", ""), dispositivo.codigo_hash.upper())
            self.assertIsNone(dispositivo.cliente)

    def test_el_codigo_en_claro_no_esta_en_la_base(self):
        _, resultado = crear_tarjetas(3)
        claros = {codigo for _, codigo in resultado} | {codigo.replace("-", "") for _, codigo in resultado}
        guardados = set(Dispositivo.objects.values_list("codigo_hash", flat=True))
        self.assertFalse(claros & guardados)

    def test_serial_manual(self):
        _, resultado = servicio.crear_lote(nombre="Placa", cantidad=1, serial_manual="esp-test-01")
        self.assertEqual(resultado[0][0], "ESP-TEST-01")
        self.assertTrue(Dispositivo.objects.filter(serial="ESP-TEST-01").exists())

    def test_serial_manual_exige_cantidad_uno(self):
        with self.assertRaises(ErrorDispositivos):
            servicio.crear_lote(nombre="X", cantidad=2, serial_manual="ESP-TEST-01")
        self.assertFalse(LoteTarjetas.objects.exists())

    def test_serial_manual_duplicado_o_invalido(self):
        servicio.crear_lote(nombre="Uno", cantidad=1, serial_manual="ESP-TEST-01")
        with self.assertRaises(ErrorDispositivos):
            servicio.crear_lote(nombre="Dos", cantidad=1, serial_manual="ESP-TEST-01")
        with self.assertRaises(ErrorDispositivos):
            servicio.crear_lote(nombre="Tres", cantidad=1, serial_manual="a b")
        self.assertEqual(LoteTarjetas.objects.count(), 1)

    def test_nombre_repetido_y_cantidades_fuera_de_rango(self):
        servicio.crear_lote(nombre="Lote A", cantidad=1)
        with self.assertRaises(ValidationError):
            servicio.crear_lote(nombre="Lote A", cantidad=1)
        for cantidad in (0, 501):
            with self.assertRaises(ValidationError):
                servicio.crear_lote(nombre=f"Lote {cantidad}", cantidad=cantidad)


class VerificarCredencialTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]

    def test_credencial_correcta_con_variantes_de_escritura(self):
        for serial, codigo in (
            (self.serial, self.codigo),
            (self.serial.lower(), self.codigo.lower()),
            (f" {self.serial} ", self.codigo.replace("-", " ")),
            (self.serial, self.codigo.replace("-", "")),
        ):
            self.assertEqual(servicio.verificar_credencial(serial, codigo).serial, self.serial)

    def test_credencial_incorrecta(self):
        self.assertIsNone(servicio.verificar_credencial(self.serial, "AAAA-AAAA-AAAA"))
        self.assertIsNone(servicio.verificar_credencial("CP-NOEXISTE", self.codigo))
        self.assertIsNone(servicio.verificar_credencial("", ""))
        self.assertIsNone(servicio.verificar_credencial(None, None))


class VincularTests(TestCase):
    def setUp(self):
        cache.clear()
        _, tarjetas = crear_tarjetas(3)
        self.tarjetas = tarjetas
        self.cliente = crear_cliente().cliente

    def test_vincula_una_vez(self):
        serial, codigo = self.tarjetas[0]
        dispositivo = servicio.vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.cliente)
        self.assertEqual(dispositivo.cliente, self.cliente)
        self.assertIsNotNone(dispositivo.vinculado_en)
        self.assertEqual(dispositivo.estado, EstadoDispositivo.VINCULADO)
        evento = EventoDispositivo.objects.filter(dispositivo=dispositivo, tipo=TipoEvento.VINCULADO).get()
        self.assertEqual(evento.cliente, self.cliente)
        self.assertEqual(evento.actor, self.cliente.usuario)

    def test_un_solo_uso(self):
        serial, codigo = self.tarjetas[0]
        servicio.vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.cliente)
        otro = crear_cliente(correo="otro@example.com").cliente
        with self.assertRaises(ErrorDispositivos) as contexto:
            servicio.vincular_dispositivo(serial=serial, codigo=codigo, cliente=otro)
        self.assertEqual(str(contexto.exception), servicio.MENSAJE_TARJETA_INVALIDA)

    def test_codigo_incorrecto_y_serial_inexistente_dan_el_mismo_mensaje(self):
        serial, _ = self.tarjetas[0]
        mensajes = set()
        for datos in ((serial, "AAAA-AAAA-AAAA"), ("CP-NOEXISTE", "AAAA-AAAA-AAAA")):
            with self.assertRaises(ErrorDispositivos) as contexto:
                servicio.vincular_dispositivo(serial=datos[0], codigo=datos[1], cliente=self.cliente)
            mensajes.add(str(contexto.exception))
        self.assertEqual(mensajes, {servicio.MENSAJE_TARJETA_INVALIDA})

    def test_dispositivo_bloqueado_no_se_puede_registrar(self):
        serial, codigo = self.tarjetas[0]
        servicio.bloquear(Dispositivo.objects.get(serial=serial).pk, crear_operador(), "Robada")
        with self.assertRaises(ErrorDispositivos):
            servicio.vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.cliente)

    def test_limite_de_vehiculos_por_cliente(self):
        ConfiguracionPlataforma.objects.update(max_vehiculos_por_cliente=2)
        cache.clear()
        for serial, codigo in self.tarjetas[:2]:
            servicio.vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.cliente)
        serial, codigo = self.tarjetas[2]
        with self.assertRaises(ErrorDispositivos):
            servicio.vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.cliente)
        self.assertIsNone(Dispositivo.objects.get(serial=serial).cliente)


class BloqueoTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.dispositivo = Dispositivo.objects.get(serial=tarjetas[0][0])
        self.operador = crear_operador()

    def test_bloquear_y_desbloquear(self):
        servicio.bloquear(self.dispositivo.pk, self.operador, "  Sospecha de clonación  ")
        self.dispositivo.refresh_from_db()
        self.assertTrue(self.dispositivo.bloqueado)
        self.assertEqual(self.dispositivo.bloqueado_motivo, "Sospecha de clonación")
        self.assertIsNotNone(self.dispositivo.bloqueado_en)
        servicio.desbloquear(self.dispositivo.pk, self.operador)
        self.dispositivo.refresh_from_db()
        self.assertFalse(self.dispositivo.bloqueado)
        self.assertIsNone(self.dispositivo.bloqueado_motivo)
        tipos = list(self.dispositivo.eventos.order_by("id").values_list("tipo", flat=True))
        self.assertEqual(tipos, [TipoEvento.GENERADO, TipoEvento.BLOQUEADO, TipoEvento.DESBLOQUEADO])

    def test_validaciones(self):
        with self.assertRaises(ErrorDispositivos):
            servicio.bloquear(self.dispositivo.pk, self.operador, "   ")
        with self.assertRaises(ErrorDispositivos):
            servicio.bloquear(self.dispositivo.pk, self.operador, "x" * 201)
        with self.assertRaises(ErrorDispositivos):
            servicio.desbloquear(self.dispositivo.pk, self.operador)
        servicio.bloquear(self.dispositivo.pk, self.operador, "Motivo")
        with self.assertRaises(ErrorDispositivos):
            servicio.bloquear(self.dispositivo.pk, self.operador, "Otra vez")


class DesvincularTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]
        self.cliente = crear_cliente().cliente
        self.dispositivo = servicio.vincular_dispositivo(serial=self.serial, codigo=self.codigo, cliente=self.cliente)

    def test_el_operador_no_puede(self):
        with self.assertRaises(ErrorDispositivos):
            servicio.desvincular(self.dispositivo.pk, crear_operador())
        self.dispositivo.refresh_from_db()
        self.assertEqual(self.dispositivo.cliente, self.cliente)

    def test_el_administrador_si(self):
        admin = crear_administrador()
        servicio.desvincular(self.dispositivo.pk, admin, " Cambio de dueño ")
        self.dispositivo.refresh_from_db()
        self.assertIsNone(self.dispositivo.cliente)
        self.assertIsNone(self.dispositivo.vinculado_en)
        self.assertEqual(self.dispositivo.estado, EstadoDispositivo.DISPONIBLE)
        evento = self.dispositivo.eventos.filter(tipo=TipoEvento.DESVINCULADO).get()
        self.assertEqual(evento.cliente, self.cliente)
        self.assertEqual(evento.actor, admin)
        self.assertEqual(evento.nota, "Cambio de dueño")

    def test_superusuario_cuenta_como_administrador(self):
        from apps.usuarios.tests.utiles import crear_superusuario

        servicio.desvincular(self.dispositivo.pk, crear_superusuario())
        self.dispositivo.refresh_from_db()
        self.assertIsNone(self.dispositivo.cliente)

    def test_no_vinculado(self):
        admin = crear_administrador()
        servicio.desvincular(self.dispositivo.pk, admin)
        with self.assertRaises(ErrorDispositivos):
            servicio.desvincular(self.dispositivo.pk, admin)

    def test_tras_desvincular_se_puede_registrar_otro_cliente(self):
        admin = crear_administrador()
        servicio.desvincular(self.dispositivo.pk, admin)
        otro = crear_cliente(correo="nuevo@example.com").cliente
        # el código original sigue siendo la credencial de la tarjeta
        nuevo = servicio.vincular_dispositivo(serial=self.serial, codigo=self.codigo, cliente=otro)
        self.assertEqual(nuevo.cliente, otro)
