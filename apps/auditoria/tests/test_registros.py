from django.test import TestCase

from apps.auditoria import acciones
from apps.auditoria.models import Registro
from apps.auditoria.selectors.registros import registros_para_panel, ultimo_registro
from apps.auditoria.services.registro import registrar
from apps.usuarios.tests.utiles import crear_administrador


class RegistroTests(TestCase):
    def setUp(self):
        self.admin = crear_administrador()

    def test_registra_con_copia_del_correo(self):
        r = registrar(self.admin, acciones.EMPLEADO_CREADO, "empleado", 5, "ana@example.com", "Rol: Operator")
        self.assertEqual(r.actor, self.admin)
        self.assertEqual(r.actor_correo, self.admin.correo)
        self.assertEqual((r.objeto_tipo, r.objeto_id, r.detalle), ("empleado", "5", "Rol: Operator"))

    def test_sin_actor_es_sistema(self):
        r = registrar(None, acciones.CLIENTE_SUSPENDIDO, "cliente", 1)
        self.assertIsNone(r.actor)
        self.assertEqual(r.actor_correo, "sistema")
        self.assertIsNone(r.detalle)

    def test_recorta_textos_largos(self):
        r = registrar(self.admin, acciones.EMPLEADO_EDITADO, "empleado", 1, "x" * 500, "y" * 900)
        self.assertEqual(len(r.objeto_texto), 200)
        self.assertEqual(len(r.detalle), 300)

    def test_el_registro_sobrevive_si_se_borra_la_cuenta(self):
        r = registrar(self.admin, acciones.EMPLEADO_EDITADO, "empleado", 1)
        Registro.objects.filter(pk=r.pk).update(actor=None)
        r.refresh_from_db()
        self.assertEqual(r.actor_correo, self.admin.correo)

    def test_filtros(self):
        registrar(self.admin, acciones.EMPLEADO_CREADO, "empleado", 1, "ana@example.com")
        registrar(self.admin, acciones.CLIENTE_SUSPENDIDO, "cliente", 2, "luis@example.com", "Fraude")
        self.assertEqual(registros_para_panel().count(), 2)
        self.assertEqual(registros_para_panel(busqueda="luis").count(), 1)
        self.assertEqual(registros_para_panel(busqueda="fraude").count(), 1)
        self.assertEqual(registros_para_panel(accion=acciones.EMPLEADO_CREADO).count(), 1)
        self.assertEqual(registros_para_panel(accion="NO_EXISTE").count(), 2)

    def test_ultimo_registro(self):
        registrar(self.admin, acciones.CLIENTE_SUSPENDIDO, "cliente", 2, detalle="Primera")
        registrar(self.admin, acciones.CLIENTE_SUSPENDIDO, "cliente", 2, detalle="Segunda")
        self.assertEqual(ultimo_registro(acciones.CLIENTE_SUSPENDIDO, "cliente", 2).detalle, "Segunda")
        self.assertIsNone(ultimo_registro(acciones.CLIENTE_SUSPENDIDO, "cliente", 99))
