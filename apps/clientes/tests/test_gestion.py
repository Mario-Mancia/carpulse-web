from django.test import Client, TestCase
from django.urls import reverse

from apps.auditoria import acciones
from apps.auditoria.models import Registro
from apps.clientes.selectors.clientes import clientes_para_panel, resumen_clientes
from apps.clientes.services import gestion
from apps.clientes.services.clientes import asegurar_cliente
from apps.clientes.services.gestion import ErrorClientes
from apps.telemetria.tests.utiles import cliente_con_dispositivo, tarjetas_nuevas
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_PENDIENTE, ESTADO_SUSPENDIDO, GRUPO_CLIENTE
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador


class SuspensionTests(TestCase):
    def setUp(self):
        self.operador = crear_operador()
        self.usuario = crear_cliente()
        self.cliente = self.usuario.cliente

    def test_suspender_bloquea_la_cuenta_y_cierra_sesiones(self):
        sesion = Client()
        sesion.force_login(self.usuario, backend=BACKEND)
        self.assertEqual(sesion.get(reverse("customer:panel")).status_code, 200)

        gestion.suspender(self.cliente.pk, self.operador, "Pagos en disputa")
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.estado_id, ESTADO_SUSPENDIDO)
        self.assertFalse(self.usuario.is_active)
        self.assertFalse(self.usuario.tiene_algun_rol((GRUPO_CLIENTE,)))
        self.assertEqual(sesion.get(reverse("customer:panel")).status_code, 302)
        registro = Registro.objects.get(accion=acciones.CLIENTE_SUSPENDIDO)
        self.assertEqual((registro.actor, registro.detalle, registro.objeto_id), (self.operador, "Pagos en disputa", str(self.cliente.pk)))

    def test_reactivar(self):
        gestion.suspender(self.cliente.pk, self.operador, "Prueba")
        gestion.reactivar(self.cliente.pk, crear_administrador())
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.estado_id, ESTADO_ACTIVO)
        self.assertTrue(self.usuario.is_active)
        self.assertTrue(self.usuario.tiene_algun_rol((GRUPO_CLIENTE,)))
        self.assertTrue(Registro.objects.filter(accion=acciones.CLIENTE_REACTIVADO).exists())

    def test_motivo_obligatorio_y_acotado(self):
        for motivo in ("", "   ", None, "x" * 201):
            with self.assertRaises(ErrorClientes):
                gestion.suspender(self.cliente.pk, self.operador, motivo)
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.estado_id, ESTADO_ACTIVO)

    def test_estados_incorrectos(self):
        with self.assertRaises(ErrorClientes):
            gestion.reactivar(self.cliente.pk, self.operador)  # no está suspendida
        gestion.suspender(self.cliente.pk, self.operador, "Uno")
        with self.assertRaises(ErrorClientes):
            gestion.suspender(self.cliente.pk, self.operador, "Dos")  # ya está suspendida
        self.usuario.estado_id = ESTADO_PENDIENTE
        self.usuario.save()
        with self.assertRaises(ErrorClientes):
            gestion.suspender(self.cliente.pk, self.operador, "Tres")

    def test_solo_el_personal(self):
        for actor in (crear_cliente("otro@example.com"), None):
            with self.assertRaises(ErrorClientes):
                gestion.suspender(self.cliente.pk, actor, "Motivo")

    def test_no_se_suspende_a_una_cuenta_del_equipo(self):
        cliente_del_equipo = asegurar_cliente(crear_administrador(correo="otro-admin@example.com", codigo="EMP-777"))
        with self.assertRaises(ErrorClientes):
            gestion.suspender(cliente_del_equipo.pk, self.operador, "Motivo")


class SelectoresClientesTests(TestCase):
    def setUp(self):
        self.ana, _, _ = cliente_con_dispositivo("ana@example.com")
        self.luis = crear_cliente("luis@example.com")

    def test_cuenta_dispositivos_y_busca(self):
        filas = {c.correo: c.num_dispositivos for c in clientes_para_panel()}
        self.assertEqual(filas, {"ana@example.com": 1, "luis@example.com": 0})
        self.assertEqual([c.correo for c in clientes_para_panel(busqueda="LUIS")], ["luis@example.com"])
        self.assertEqual(clientes_para_panel(busqueda="nadie").count(), 0)

    def test_filtra_por_estado_y_resume(self):
        gestion.suspender(self.luis.cliente.pk, crear_operador(), "Prueba")
        self.assertEqual([c.correo for c in clientes_para_panel(estado=str(ESTADO_SUSPENDIDO))], ["luis@example.com"])
        self.assertEqual(clientes_para_panel(estado="x").count(), 2)
        resumen = resumen_clientes()
        self.assertEqual((resumen["total"], resumen["activos"], resumen["suspendidos"]), (2, 1, 1))

    def test_varios_dispositivos_no_inflan_el_conteo(self):
        from apps.dispositivos.services.dispositivos import vincular_dispositivo

        for serial, codigo in tarjetas_nuevas(2):
            vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.ana.cliente)
        self.assertEqual(clientes_para_panel(busqueda="ana").get().num_dispositivos, 3)
