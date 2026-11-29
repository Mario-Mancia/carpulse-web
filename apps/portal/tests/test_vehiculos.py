from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.dispositivos.services.dispositivos import vincular_dispositivo
from apps.telemetria.models import Alerta
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta, tarjetas_nuevas
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_operador
from apps.vehiculos.models import Vehiculo


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class VehiculosBase(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = self.dispositivo.vehiculo
        self.c = entrar(self.usuario)

    def url(self, nombre, vehiculo=None):
        return reverse(f"customer:{nombre}", args=[(vehiculo or self.vehiculo).pk])


class AccesoVehiculosTests(VehiculosBase):
    def test_anonimo_y_personal(self):
        operador = entrar(crear_operador())
        administrador = entrar(crear_administrador())
        for nombre in ("vehiculo_detalle", "vehiculo_editar", "vehiculo_alertas"):
            url = self.url(nombre)
            self.assertEqual(self.client.get(url).status_code, 302, nombre)
            self.assertEqual(operador.get(url).status_code, 403, nombre)
            self.assertEqual(administrador.get(url).status_code, 403, nombre)

    def test_el_vehiculo_de_otro_cliente_da_404(self):
        _, ajeno, _ = cliente_con_dispositivo("ajeno@example.com")
        for nombre in ("vehiculo_detalle", "vehiculo_editar", "vehiculo_alertas"):
            self.assertEqual(self.c.get(self.url(nombre, ajeno.vehiculo)).status_code, 404, nombre)
        respuesta = self.c.post(self.url("vehiculo_editar", ajeno.vehiculo), {"alias": "Hackeado"})
        self.assertEqual(respuesta.status_code, 404)
        ajeno.vehiculo.refresh_from_db()
        self.assertNotEqual(ajeno.vehiculo.alias, "Hackeado")

    def test_vehiculo_archivado_no_se_ve(self):
        Vehiculo.objects.filter(pk=self.vehiculo.pk).update(activo=False, dispositivo=None)
        self.assertEqual(self.c.get(self.url("vehiculo_detalle")).status_code, 404)


class PanelVehiculosTests(VehiculosBase):
    def test_muestra_el_vehiculo_y_enlaza_al_detalle(self):
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "Vehículo 1")
        self.assertContains(respuesta, self.dispositivo.serial)
        self.assertContains(respuesta, self.url("vehiculo_detalle"))

    def test_crea_el_vehiculo_de_dispositivos_anteriores(self):
        Vehiculo.objects.all().delete()
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "Vehículo 1")
        self.assertEqual(Vehiculo.objects.filter(cliente=self.usuario.cliente, activo=True).count(), 1)

    def test_cuenta_alertas_de_la_semana(self):
        crear_alerta(self.dispositivo, 1, severidad=2)
        crear_alerta(self.dispositivo, 2, severidad=1)
        crear_alerta(self.dispositivo, 3, severidad=1)
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "1 críticas")
        self.assertContains(respuesta, "2 advertencias")

    def test_no_muestra_vehiculos_ajenos(self):
        _, ajeno, _ = cliente_con_dispositivo("ajeno@example.com")
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, self.dispositivo.serial)
        self.assertNotContains(respuesta, ajeno.serial)

    def test_agregar_tarjeta_crea_otro_vehiculo(self):
        serial, codigo = tarjetas_nuevas(1)[0]
        self.c.post(reverse("customer:agregar_dispositivo"), {"serial": serial, "codigo": codigo})
        respuesta = self.c.get(reverse("customer:panel"))
        self.assertContains(respuesta, "Vehículo 2")


class DetalleVehiculoTests(VehiculosBase):
    def test_sin_datos_todavia(self):
        respuesta = self.c.get(self.url("vehiculo_detalle"))
        self.assertContains(respuesta, "Aún no reportado")
        self.assertContains(respuesta, "Sin alertas")
        self.assertContains(respuesta, "Aún no hay datos")

    def test_muestra_lo_que_reporto_el_dispositivo(self):
        Vehiculo.objects.filter(pk=self.vehiculo.pk).update(
            vin="1HGBH41JXMN109186", protocolo_obd="ISO9141-2", monitores="ooinoo", monitores_en=timezone.now()
        )
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        respuesta = self.c.get(self.url("vehiculo_detalle"))
        self.assertContains(respuesta, "1HGBH41JXMN109186")
        self.assertContains(respuesta, "ISO9141-2")
        self.assertContains(respuesta, "Sistema EVAP")
        self.assertContains(respuesta, "Sobrecalentamiento del motor")
        self.assertContains(respuesta, "118 °C")

    def test_usa_la_unidad_del_cliente(self):
        self.usuario.cliente.unidad_distancia = "MI"
        self.usuario.cliente.save()
        crear_alerta(self.dispositivo, 1, tipo="mil", severidad=1, valor_1=100.0)
        self.assertContains(self.c.get(self.url("vehiculo_detalle")), "62 mi")


class EditarVehiculoTests(VehiculosBase):
    def test_guardar(self):
        url = self.url("vehiculo_editar")
        self.assertEqual(self.c.get(url).status_code, 200)
        respuesta = self.c.post(
            url, {"alias": "Mi Corolla", "marca": "Toyota", "modelo": "Corolla", "anio": "2004", "placa": "p-123456"}
        )
        self.assertRedirects(respuesta, self.url("vehiculo_detalle"), fetch_redirect_response=False)
        self.vehiculo.refresh_from_db()
        self.assertEqual(
            (self.vehiculo.alias, self.vehiculo.marca, self.vehiculo.anio, self.vehiculo.placa),
            ("Mi Corolla", "Toyota", 2004, "P-123456"),
        )

    def test_invalido(self):
        respuesta = self.c.post(self.url("vehiculo_editar"), {"alias": "", "anio": "1800"})
        self.assertEqual(respuesta.status_code, 400)
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.alias, "Vehículo 1")
        self.assertIsNone(self.vehiculo.anio)

    def test_no_se_puede_cambiar_el_vin_ni_el_dispositivo(self):
        self.c.post(self.url("vehiculo_editar"), {"alias": "Otro", "vin": "1HGBH41JXMN109186", "activo": ""})
        self.vehiculo.refresh_from_db()
        self.assertIsNone(self.vehiculo.vin)
        self.assertTrue(self.vehiculo.activo)


class AlertasVehiculoTests(VehiculosBase):
    def test_lista_y_filtra(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        crear_alerta(self.dispositivo, 2, tipo="cab", severidad=1, valor_1=55.0)
        url = self.url("vehiculo_alertas")
        todas = self.c.get(url)
        self.assertContains(todas, "Sobrecalentamiento del motor")
        self.assertContains(todas, "Temperatura alta en la cabina")
        criticas = self.c.get(url, {"severidad": "2"})
        self.assertContains(criticas, "Sobrecalentamiento del motor")
        self.assertNotContains(criticas, "Temperatura alta en la cabina")
        por_tipo = self.c.get(url, {"tipo": "cab"})
        self.assertNotContains(por_tipo, "Sobrecalentamiento del motor")

    def test_filtro_invalido_se_ignora(self):
        crear_alerta(self.dispositivo, 1)
        respuesta = self.c.get(self.url("vehiculo_alertas"), {"severidad": "99"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Sobrecalentamiento del motor")

    def test_pagina(self):
        ahora = timezone.now()
        Alerta.objects.bulk_create(
            [
                Alerta(
                    dispositivo=self.dispositivo, vehiculo=self.vehiculo, id_evento=f"1-{n}", tipo="ect",
                    severidad=1, valor_1=100.0, ocurrida_en=ahora,
                )
                for n in range(1, 31)
            ]
        )
        url = self.url("vehiculo_alertas")
        self.assertContains(self.c.get(url), "Página 1 de 2")
        self.assertEqual(self.c.get(url, {"pagina": 2}).status_code, 200)

    def test_vacio(self):
        self.assertContains(self.c.get(self.url("vehiculo_alertas")), "No hay alertas")

    def test_no_ve_alertas_de_otro_vehiculo(self):
        _, ajeno, _ = cliente_con_dispositivo("ajeno@example.com")
        crear_alerta(ajeno, 1, tipo="gas", severidad=2, valor_1=900.0)
        self.assertNotContains(self.c.get(self.url("vehiculo_alertas")), "Gas detectado")
