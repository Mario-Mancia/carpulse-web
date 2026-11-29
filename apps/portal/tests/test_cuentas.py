from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from apps.auditoria import acciones
from apps.auditoria.models import Registro
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta
from apps.usuarios.constants import ESTADO_ACTIVO, ESTADO_SUSPENDIDO, GRUPO_ADMINISTRADOR, GRUPO_OPERADOR
from apps.usuarios.models import Usuario
from apps.usuarios.tests.utiles import BACKEND, CLAVE, crear_administrador, crear_cliente, crear_operador


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.admin_u = crear_administrador()
        self.operador_u = crear_operador()
        self.admin = entrar(self.admin_u)
        self.operador = entrar(self.operador_u)
        self.cliente_u, self.dispositivo, _ = cliente_con_dispositivo()
        self.cliente_id = self.cliente_u.cliente.pk

    def url(self, nombre, *args):
        return reverse(f"gestion:{nombre}", args=args)


class AccesoTests(Base):
    def test_anonimo_y_cliente(self):
        urls = [
            self.url("empleados"), self.url("empleado_nuevo"), self.url("empleado_detalle", self.operador_u.pk),
            self.url("clientes"), self.url("cliente_detalle", self.cliente_id), self.url("auditoria"),
        ]
        cliente = entrar(self.cliente_u)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302, url)
            self.assertEqual(cliente.get(url).status_code, 403, url)

    def test_el_operador_solo_ve_clientes(self):
        for nombre, args in (("clientes", ()), ("cliente_detalle", (self.cliente_id,))):
            self.assertEqual(self.operador.get(self.url(nombre, *args)).status_code, 200, nombre)
        for nombre, args in (
            ("empleados", ()), ("empleado_nuevo", ()), ("empleado_detalle", (self.operador_u.pk,)), ("auditoria", ()),
        ):
            self.assertEqual(self.operador.get(self.url(nombre, *args)).status_code, 403, nombre)
        self.assertEqual(self.operador.post(self.url("empleado_clave", self.admin_u.pk)).status_code, 403)
        self.assertEqual(self.operador.post(self.url("empleado_nuevo"), {"correo": "x@example.com"}).status_code, 403)

    def test_el_administrador_ve_todo(self):
        for nombre, args in (
            ("empleados", ()), ("empleado_nuevo", ()), ("empleado_detalle", (self.operador_u.pk,)),
            ("clientes", ()), ("cliente_detalle", (self.cliente_id,)), ("auditoria", ()),
        ):
            self.assertEqual(self.admin.get(self.url(nombre, *args)).status_code, 200, nombre)

    def test_enlaces_del_panel(self):
        panel_operador = self.operador.get(self.url("panel"))
        self.assertContains(panel_operador, self.url("clientes"))
        self.assertNotContains(panel_operador, self.url("empleados"))
        self.assertNotContains(panel_operador, self.url("auditoria"))
        panel_admin = self.admin.get(self.url("panel"))
        for nombre in ("clientes", "empleados", "auditoria"):
            self.assertContains(panel_admin, self.url(nombre))


class EmpleadosTests(Base):
    def datos(self, **cambios):
        datos = {
            "correo": "Nuevo@Example.com", "nombres": "Ana", "apellidos": "Ruiz", "telefono": "",
            "rol": GRUPO_OPERADOR, "codigo_empleado": "EMP-100", "cargo": "Soporte", "fecha_contratacion": "", "clave": "",
        }
        datos.update(cambios)
        return datos

    def test_lista_y_filtros(self):
        respuesta = self.admin.get(self.url("empleados"))
        self.assertContains(respuesta, self.operador_u.correo)
        self.assertContains(respuesta, "Operador")
        solo_admins = self.admin.get(self.url("empleados"), {"rol": GRUPO_ADMINISTRADOR})
        self.assertContains(solo_admins, self.admin_u.correo)
        self.assertNotContains(solo_admins, self.operador_u.correo)
        buscado = self.admin.get(self.url("empleados"), {"q": "operador@"})
        self.assertContains(buscado, self.operador_u.correo)
        self.assertNotContains(buscado, self.admin_u.correo)

    def test_crear_con_clave_generada(self):
        respuesta = self.admin.post(self.url("empleado_nuevo"), self.datos())
        self.assertEqual(respuesta.status_code, 200)
        clave = respuesta.context["clave"]
        self.assertContains(respuesta, clave)
        self.assertContains(respuesta, "una sola vez")
        usuario = Usuario.objects.get(correo="nuevo@example.com")
        self.assertTrue(usuario.check_password(clave))
        self.assertTrue(usuario.tiene_algun_rol((GRUPO_OPERADOR,)))
        self.assertTrue(Registro.objects.filter(accion=acciones.EMPLEADO_CREADO).exists())
        # la contraseña no se vuelve a mostrar
        self.assertNotContains(self.admin.get(self.url("empleado_detalle", usuario.pk)), clave)

    def test_crear_con_clave_propia(self):
        respuesta = self.admin.post(self.url("empleado_nuevo"), self.datos(clave=CLAVE))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "que usted escribió")
        self.assertNotContains(respuesta, CLAVE)
        self.assertTrue(Usuario.objects.get(correo="nuevo@example.com").check_password(CLAVE))

    def test_crear_invalido(self):
        antes = Usuario.objects.count()
        for cambios in (
            {"correo": self.operador_u.correo}, {"clave": "123"}, {"rol": "Customer"}, {"nombres": "Ana3"},
            {"codigo_empleado": "EMP-001"},
        ):
            respuesta = self.admin.post(self.url("empleado_nuevo"), self.datos(**cambios))
            self.assertEqual(respuesta.status_code, 400, cambios)
        self.assertEqual(Usuario.objects.count(), antes)

    def datos_edicion(self, **cambios):
        datos = {
            "nombres": "Marta", "apellidos": "Gómez", "telefono": "", "estado": ESTADO_ACTIVO, "rol": GRUPO_OPERADOR,
            "codigo_empleado": "EMP-001", "cargo": "Soporte", "fecha_contratacion": "", "empleado_activo": "on",
        }
        datos.update(cambios)
        return datos

    def test_editar(self):
        url = self.url("empleado_detalle", self.operador_u.pk)
        self.assertContains(self.admin.get(url), "Marta")
        respuesta = self.admin.post(url, self.datos_edicion(cargo="Jefe de turno", rol=GRUPO_ADMINISTRADOR))
        self.assertRedirects(respuesta, url, fetch_redirect_response=False)
        self.operador_u.empleado.refresh_from_db()
        self.assertEqual(self.operador_u.empleado.cargo, "Jefe de turno")
        self.assertTrue(self.operador_u.groups.filter(name=GRUPO_ADMINISTRADOR).exists())

    def test_editarse_a_si_mismo_sin_perder_el_rol(self):
        url = self.url("empleado_detalle", self.admin_u.pk)
        respuesta = self.admin.post(url, self.datos_edicion(rol=GRUPO_OPERADOR, codigo_empleado="EMP-900"))
        self.assertEqual(respuesta.status_code, 400)
        self.assertContains(respuesta, "sí mismo", status_code=400)
        self.assertContains(self.admin.get(url), "Es su propia cuenta")
        self.assertNotContains(self.admin.get(url), self.url("empleado_clave", self.admin_u.pk))

    def test_restablecer_clave(self):
        respuesta = self.admin.post(self.url("empleado_clave", self.operador_u.pk))
        self.assertEqual(respuesta.status_code, 200)
        clave = respuesta.context["clave"]
        self.assertContains(respuesta, "Contraseña restablecida")
        self.operador_u.refresh_from_db()
        self.assertTrue(self.operador_u.check_password(clave))
        self.assertEqual(self.operador.get(self.url("clientes")).status_code, 302)  # su sesión se cerró

    def test_restablecer_la_propia_no_se_puede(self):
        respuesta = self.admin.post(self.url("empleado_clave", self.admin_u.pk))
        self.assertRedirects(respuesta, self.url("empleado_detalle", self.admin_u.pk), fetch_redirect_response=False)
        self.admin_u.refresh_from_db()
        self.assertTrue(self.admin_u.check_password(CLAVE))

    def test_un_cliente_no_es_empleado(self):
        self.assertEqual(self.admin.get(self.url("empleado_detalle", self.cliente_u.pk)).status_code, 404)
        self.assertEqual(self.admin.post(self.url("empleado_clave", self.cliente_u.pk)).status_code, 404)


class ClientesTests(Base):
    def test_lista_busca_y_filtra(self):
        crear_cliente("otra@example.com")
        respuesta = self.operador.get(self.url("clientes"))
        self.assertContains(respuesta, self.cliente_u.correo)
        self.assertContains(respuesta, "otra@example.com")
        buscado = self.operador.get(self.url("clientes"), {"q": "otra"})
        self.assertNotContains(buscado, self.cliente_u.correo)
        suspendidos = self.operador.get(self.url("clientes"), {"estado": str(ESTADO_SUSPENDIDO)})
        self.assertNotContains(suspendidos, self.cliente_u.correo)

    def test_detalle_muestra_dispositivos_pero_no_alertas(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        respuesta = self.operador.get(self.url("cliente_detalle", self.cliente_id))
        self.assertContains(respuesta, self.dispositivo.serial)
        self.assertContains(respuesta, "Vehículo 1")
        self.assertNotContains(respuesta, "Sobrecalentamiento")

    def test_suspender_y_reactivar(self):
        detalle = self.url("cliente_detalle", self.cliente_id)
        respuesta = self.operador.post(self.url("cliente_suspender", self.cliente_id), {"motivo": "Fraude"})
        self.assertRedirects(respuesta, detalle, fetch_redirect_response=False)
        self.cliente_u.refresh_from_db()
        self.assertEqual(self.cliente_u.estado_id, ESTADO_SUSPENDIDO)
        pagina = self.operador.get(detalle)
        self.assertContains(pagina, "Fraude")
        self.assertContains(pagina, "Reactivar cuenta")

        self.operador.post(self.url("cliente_reactivar", self.cliente_id))
        self.cliente_u.refresh_from_db()
        self.assertEqual(self.cliente_u.estado_id, ESTADO_ACTIVO)

    def test_suspender_sin_motivo(self):
        respuesta = self.operador.post(self.url("cliente_suspender", self.cliente_id), {"motivo": ""}, follow=True)
        self.assertContains(respuesta, "Indique el motivo")
        self.cliente_u.refresh_from_db()
        self.assertEqual(self.cliente_u.estado_id, ESTADO_ACTIVO)

    def test_cliente_inexistente(self):
        self.assertEqual(self.operador.get(self.url("cliente_detalle", 999999)).status_code, 404)
        self.assertEqual(self.operador.post(self.url("cliente_suspender", 999999), {"motivo": "x"}).status_code, 404)

    def test_solo_post_en_las_acciones(self):
        self.assertEqual(self.operador.get(self.url("cliente_suspender", self.cliente_id)).status_code, 405)
        self.assertEqual(self.operador.get(self.url("cliente_reactivar", self.cliente_id)).status_code, 405)


class AuditoriaVistaTests(Base):
    def test_registra_y_filtra(self):
        self.operador.post(self.url("cliente_suspender", self.cliente_id), {"motivo": "Fraude"})
        self.admin.post(self.url("empleado_clave", self.operador_u.pk))
        todo = self.admin.get(self.url("auditoria"))
        self.assertContains(todo, "<td>Cliente suspendido</td>")
        self.assertContains(todo, "<td>Contraseña restablecida</td>")
        self.assertContains(todo, "Fraude")
        filtrado = self.admin.get(self.url("auditoria"), {"accion": acciones.CLIENTE_SUSPENDIDO})
        self.assertContains(filtrado, "Fraude")
        self.assertNotContains(filtrado, "<td>Contraseña restablecida</td>")
        self.assertContains(filtrado, "<td>Cliente suspendido</td>")
        buscado = self.admin.get(self.url("auditoria"), {"q": "fraude"})
        self.assertContains(buscado, self.cliente_u.correo)
