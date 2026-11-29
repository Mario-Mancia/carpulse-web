from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse

from apps.auditoria import acciones
from apps.auditoria.models import Registro
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_INACTIVO, GRUPO_ADMINISTRADOR, GRUPO_OPERADOR
from apps.usuarios.models import Empleado, EstadoUsuario, Usuario
from apps.usuarios.services import personal
from apps.usuarios.services.usuarios import ErrorUsuarios
from apps.usuarios.tests.utiles import BACKEND, CLAVE, crear_administrador, crear_cliente, crear_operador


def datos_nuevo(**cambios):
    datos = {
        "correo": "nuevo@example.com", "nombres": "Ana", "apellidos": "Ruiz", "telefono": "",
        "rol": GRUPO_OPERADOR, "codigo_empleado": "emp-100", "cargo": "Soporte", "fecha_contratacion": None,
    }
    datos.update(cambios)
    return datos


def datos_edicion(usuario, **cambios):
    datos = {
        "estado": EstadoUsuario.objects.get(pk=ESTADO_ACTIVO),
        "nombres": usuario.nombres,
        "apellidos": usuario.apellidos,
        "telefono": usuario.telefono,
        "rol": GRUPO_OPERADOR,
        "codigo_empleado": usuario.empleado.codigo_empleado,
        "cargo": usuario.empleado.cargo,
        "fecha_contratacion": None,
        "empleado_activo": True,
    }
    datos.update(cambios)
    return datos


class GenerarClaveTests(TestCase):
    def test_clave_segura_y_distinta(self):
        claves = {personal.generar_clave() for _ in range(20)}
        self.assertEqual(len(claves), 20)
        for clave in claves:
            self.assertEqual(len(clave), 14)
            self.assertTrue(any(c.islower() for c in clave) and any(c.isupper() for c in clave))
            self.assertTrue(any(c.isdigit() for c in clave))
            self.assertFalse(set(clave) & set("0O1Il"))


class CrearPersonalTests(TestCase):
    def setUp(self):
        self.admin = crear_administrador()

    def test_genera_la_clave_y_audita(self):
        usuario, clave = personal.crear_personal(actor=self.admin, **datos_nuevo())
        self.assertTrue(clave)
        self.assertTrue(usuario.check_password(clave))
        self.assertTrue(usuario.is_staff)
        self.assertTrue(usuario.groups.filter(name=GRUPO_OPERADOR).exists())
        self.assertEqual(usuario.empleado.codigo_empleado, "EMP-100")
        registro = Registro.objects.get(accion=acciones.EMPLEADO_CREADO)
        self.assertEqual((registro.actor, registro.objeto_id), (self.admin, str(usuario.pk)))
        self.assertNotIn(clave, registro.detalle)

    def test_con_clave_propia_no_la_devuelve(self):
        usuario, clave = personal.crear_personal(actor=self.admin, **datos_nuevo(), clave=CLAVE)
        self.assertIsNone(clave)
        self.assertTrue(usuario.check_password(CLAVE))

    def test_clave_debil_no_crea_nada(self):
        antes = Usuario.objects.count()
        with self.assertRaises(ValidationError):
            personal.crear_personal(actor=self.admin, **datos_nuevo(), clave="123")
        self.assertEqual(Usuario.objects.count(), antes)
        self.assertFalse(Registro.objects.filter(accion=acciones.EMPLEADO_CREADO).exists())

    def test_correo_y_codigo_repetidos(self):
        personal.crear_personal(actor=self.admin, **datos_nuevo())
        with self.assertRaises(ValidationError):
            personal.crear_personal(actor=self.admin, **datos_nuevo(codigo_empleado="EMP-101"))
        with self.assertRaises(ValidationError):
            personal.crear_personal(actor=self.admin, **datos_nuevo(correo="otro@example.com"))
        self.assertEqual(Empleado.objects.filter(codigo_empleado="EMP-100").count(), 1)

    def test_solo_un_administrador(self):
        for actor in (crear_operador(), crear_cliente(), None):
            with self.assertRaises(ErrorUsuarios):
                personal.crear_personal(actor=actor, **datos_nuevo())
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_rol_invalido(self):
        with self.assertRaises(ErrorUsuarios):
            personal.crear_personal(actor=self.admin, **datos_nuevo(rol="Customer"))


class EditarPersonalTests(TestCase):
    def setUp(self):
        self.admin = crear_administrador()
        self.operador = crear_operador()

    def test_cambia_rol_y_estado_y_audita(self):
        datos = datos_edicion(
            self.operador, rol=GRUPO_ADMINISTRADOR, estado=EstadoUsuario.objects.get(pk=ESTADO_INACTIVO)
        )
        usuario = personal.editar_personal(self.admin, self.operador.pk, datos)
        self.assertTrue(usuario.groups.filter(name=GRUPO_ADMINISTRADOR).exists())
        self.assertFalse(usuario.is_active)
        detalle = Registro.objects.get(accion=acciones.EMPLEADO_EDITADO).detalle
        self.assertIn("rol Operator → Administrator", detalle)
        self.assertIn("estado Activo → Inactivo", detalle)

    def test_solo_datos_personales(self):
        personal.editar_personal(self.admin, self.operador.pk, datos_edicion(self.operador, cargo="Jefe de turno"))
        self.operador.empleado.refresh_from_db()
        self.assertEqual(self.operador.empleado.cargo, "Jefe de turno")
        self.assertEqual(Registro.objects.get(accion=acciones.EMPLEADO_EDITADO).detalle, "Datos personales")

    def test_las_reglas_de_la_base_siguen_valiendo(self):
        with self.assertRaises(ErrorUsuarios):  # quitarse a sí mismo el rol de administrador
            personal.editar_personal(self.admin, self.admin.pk, datos_edicion(self.admin, rol=GRUPO_OPERADOR))
        self.assertFalse(Registro.objects.filter(accion=acciones.EMPLEADO_EDITADO).exists())

    def test_solo_administrador_y_solo_empleados(self):
        with self.assertRaises(ErrorUsuarios):
            personal.editar_personal(self.operador, self.operador.pk, datos_edicion(self.operador))
        cliente = crear_cliente()
        with self.assertRaises(ErrorUsuarios):
            personal.editar_personal(self.admin, cliente.pk, datos_edicion(self.operador))


class RestablecerClaveTests(TestCase):
    def setUp(self):
        self.admin = crear_administrador()
        self.operador = crear_operador()

    def test_cambia_la_clave_cierra_sesiones_y_audita(self):
        sesion = Client()
        sesion.force_login(self.operador, backend=BACKEND)
        self.assertEqual(sesion.get(reverse("gestion:panel")).status_code, 200)

        clave = personal.restablecer_clave(self.admin, self.operador.pk)
        self.operador.refresh_from_db()
        self.assertTrue(self.operador.check_password(clave))
        self.assertFalse(self.operador.check_password(CLAVE))
        self.assertEqual(sesion.get(reverse("gestion:panel")).status_code, 302)
        registro = Registro.objects.get(accion=acciones.CLAVE_RESTABLECIDA)
        self.assertNotIn(clave, registro.detalle or "")

    def test_reglas(self):
        with self.assertRaises(ErrorUsuarios):
            personal.restablecer_clave(self.admin, self.admin.pk)
        with self.assertRaises(ErrorUsuarios):
            personal.restablecer_clave(self.operador, self.admin.pk)
        with self.assertRaises(ErrorUsuarios):
            personal.restablecer_clave(self.admin, crear_cliente().pk)
