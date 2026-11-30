from decimal import Decimal

from django import forms
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.portal.templatetags import ui
from apps.telemetria.tests.utiles import crear_alerta
from apps.usuarios.tests.utiles import BACKEND, crear_cliente
from apps.vehiculos.models import Vehiculo


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.dispositivo = self.vehiculo.dispositivo
        self.c = entrar(self.usuario)

    def url(self, nombre, *args):
        return reverse(f"customer:{nombre}", args=[self.vehiculo.pk, *args])


class PanelDisenoTests(Base):
    def test_tarjeta_sin_alertas_va_en_verde(self):
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "vehiculo-tarjeta estado-ok")
        self.assertContains(respuesta, self.url("control"))
        self.assertContains(respuesta, self.url("vehiculo_detalle"))

    def test_alerta_critica_marca_la_tarjeta(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "estado-critico")
        self.assertNotContains(respuesta, "estado-ok")

    def test_advertencia_marca_la_tarjeta_en_amarillo(self):
        crear_alerta(self.dispositivo, 1, tipo="cab", severidad=1, valor_1=55.0)
        self.assertContains(self.c.get(reverse("customer:panel")), "estado-aviso")

    def test_ofrece_agregar_otra_tarjeta_mientras_haya_cupo(self):
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "tarjeta-agregar")
        self.assertContains(respuesta, "Agregar otra tarjeta")

    def test_sin_vehiculos_muestra_el_estado_vacio(self):
        respuesta = entrar(crear_cliente(correo="vacio@example.com")).get(reverse("customer:panel"))
        self.assertContains(respuesta, "Todavía no tienes dispositivos vinculados.")
        self.assertContains(respuesta, "estado-vacio")
        self.assertNotContains(respuesta, "vehiculo-tarjeta")

    def test_carga_la_hoja_de_estilos_del_panel(self):
        self.assertContains(self.c.get(reverse("customer:panel")), "panel.css")


class DetalleDisenoTests(Base):
    def test_resumen_de_alertas_y_datos(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        respuesta = self.c.get(self.url("vehiculo_detalle"))
        self.assertContains(respuesta, "kpi-icono peligro")
        self.assertContains(respuesta, "alerta-danger")
        self.assertContains(respuesta, "Críticas (30 días)")

    def test_sin_alertas_los_indicadores_van_en_verde(self):
        respuesta = self.c.get(self.url("vehiculo_detalle"))
        self.assertContains(respuesta, "kpi-icono ok")
        self.assertContains(respuesta, "Sin alertas. Todo en orden.")
        self.assertContains(respuesta, "Aún no hay datos")

    def test_monitores_con_su_icono(self):
        Vehiculo.objects.filter(pk=self.vehiculo.pk).update(monitores="ooinoo", monitores_en=timezone.now())
        respuesta = self.c.get(self.url("vehiculo_detalle"))
        self.assertContains(respuesta, "monitor-o")
        self.assertContains(respuesta, "monitor-i")

    def test_alertas_vacias_con_estado_vacio(self):
        respuesta = self.c.get(self.url("vehiculo_alertas"), {"severidad": "2"})
        self.assertContains(respuesta, "No hay alertas con ese filtro.")
        self.assertContains(respuesta, "estado-vacio")


class FormulariosDisenoTests(Base):
    def test_ajustes_ofrece_los_enlaces_de_seguridad(self):
        respuesta = self.c.get(reverse("customer:ajustes"))
        self.assertContains(respuesta, reverse("account_change_password"))
        self.assertContains(respuesta, reverse("account_email"))
        self.assertContains(respuesta, "Cuenta: ")

    def test_agregar_tarjeta_explica_donde_esta_el_codigo(self):
        respuesta = self.c.get(reverse("customer:agregar_dispositivo"))
        self.assertContains(respuesta, "¿Dónde está el código?")
        self.assertContains(respuesta, "Vincular")

    def test_errores_de_campo_marcan_el_control(self):
        respuesta = self.c.post(self.url("vehiculo_editar"), {"alias": "", "anio": "abc"})
        self.assertEqual(respuesta.status_code, 400)
        self.assertContains(respuesta, "is-invalid", status_code=400)
        self.assertContains(respuesta, "invalid-feedback", status_code=400)

    def test_editar_muestra_lo_que_reporta_el_dispositivo(self):
        respuesta = self.c.get(self.url("vehiculo_editar"))
        self.assertContains(respuesta, "Lo que reporta el dispositivo")
        self.assertContains(respuesta, "Aún no reportado")

    def test_el_control_no_repite_la_clase_del_formulario(self):
        respuesta = self.c.get(self.url("vehiculo_editar"))
        self.assertNotContains(respuesta, "form-control form-control")

    def test_formulario_de_servicio_con_volver_y_acciones(self):
        respuesta = self.c.get(self.url("mantenimiento_nuevo"))
        self.assertContains(respuesta, "acciones-formulario")
        self.assertContains(respuesta, f'href="{self.url("mantenimientos")}"')

    def test_confirmar_eliminar_va_en_zona_de_peligro(self):
        servicio = Mantenimiento.objects.create(
            vehiculo=self.vehiculo, tipo="aceite", fecha=timezone.localdate(), kilometraje=10000
        )
        respuesta = self.c.get(self.url("mantenimiento_eliminar", servicio.pk))
        self.assertContains(respuesta, "¿Eliminar este registro?")
        self.assertContains(respuesta, "zona-peligro")
        self.assertContains(respuesta, "btn btn-danger")


class TablasDisenoTests(Base):
    def test_listas_vacias_con_estado_vacio(self):
        for nombre, texto in (
            ("mantenimientos", "No hay servicios registrados."),
            ("recargas", "No hay recargas registradas."),
            ("recordatorios", "Aún no tienes recordatorios."),
        ):
            respuesta = self.c.get(self.url(nombre))
            self.assertContains(respuesta, texto, msg_prefix=nombre)
            self.assertContains(respuesta, "celda-vacia", msg_prefix=nombre)

    def test_acciones_de_cada_fila(self):
        servicio = Mantenimiento.objects.create(
            vehiculo=self.vehiculo, tipo="aceite", fecha=timezone.localdate(), kilometraje=10000
        )
        respuesta = self.c.get(self.url("mantenimientos"))
        self.assertContains(respuesta, self.url("mantenimiento_editar", servicio.pk))
        self.assertContains(respuesta, self.url("mantenimiento_eliminar", servicio.pk))
        self.assertContains(respuesta, "tabla-acciones")

    def test_el_tanque_se_muestra_con_insignia(self):
        Recarga.objects.create(
            vehiculo=self.vehiculo, fecha=timezone.localdate(), kilometraje=1000, litros=Decimal("30"), tanque_lleno=True
        )
        Recarga.objects.create(
            vehiculo=self.vehiculo, fecha=timezone.localdate(), kilometraje=1200, litros=Decimal("10"), tanque_lleno=False
        )
        respuesta = self.c.get(self.url("recargas"))
        self.assertContains(respuesta, 'text-bg-success">Lleno')
        self.assertContains(respuesta, 'text-bg-secondary">Parcial')

    def test_control_resume_con_indicadores(self):
        respuesta = self.c.get(self.url("control"))
        for texto in ("kpi-tarjeta", "nota-informativa", "Rendimiento promedio", "Próximos servicios"):
            self.assertContains(respuesta, texto)


class FormularioDePrueba(forms.Form):
    nombre = forms.CharField(widget=forms.TextInput(attrs={"class": "form-control"}))


class FiltroBsSinDuplicarTests(SimpleTestCase):
    def test_no_repite_la_clase_que_el_control_ya_trae(self):
        html = str(ui.bs(FormularioDePrueba()["nombre"]))
        self.assertEqual(html.count("form-control"), 1)

    def test_agrega_is_invalid_sin_duplicar(self):
        html = str(ui.bs(FormularioDePrueba(data={})["nombre"]))
        self.assertEqual(html.count("form-control"), 1)
        self.assertIn("is-invalid", html)
