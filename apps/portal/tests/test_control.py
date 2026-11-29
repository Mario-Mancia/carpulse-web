from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.dispositivos.services.dispositivos import vincular_dispositivo
from apps.telemetria.tests.utiles import tarjetas_nuevas
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_operador


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.c = entrar(self.usuario)
        self.hoy = timezone.localdate()

    def url(self, nombre, *args, vehiculo=None):
        return reverse(f"customer:{nombre}", args=[(vehiculo or self.vehiculo).pk, *args])

    def servicio(self, **cambios):
        datos = {"vehiculo": self.vehiculo, "tipo": "aceite", "fecha": self.hoy, "kilometraje": 10000}
        datos.update(cambios)
        return Mantenimiento.objects.create(**datos)

    def recarga(self, km, litros, **cambios):
        datos = {"vehiculo": self.vehiculo, "fecha": self.hoy, "kilometraje": km, "litros": Decimal(str(litros))}
        datos.update(cambios)
        return Recarga.objects.create(**datos)

    def segundo_vehiculo(self):
        serial, codigo = tarjetas_nuevas(1)[0]
        return vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.usuario.cliente).vehiculo

    def datos_servicio(self, **cambios):
        datos = {"tipo": "aceite", "fecha": self.hoy.isoformat(), "kilometraje": "10000", "costo": "45.50", "taller": "Taller Central", "notas": ""}
        datos.update(cambios)
        return datos

    def datos_recarga(self, **cambios):
        datos = {"fecha": self.hoy.isoformat(), "kilometraje": "5000", "litros": "30", "costo": "", "tanque_lleno": "on"}
        datos.update(cambios)
        return datos


class AccesoControlTests(Base):
    def todas_las_urls(self):
        servicio = self.servicio()
        recarga = self.recarga(1000, 30)
        recordatorio = Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="aceite", cada_km=5000)
        return [
            self.url("control"), self.url("mantenimientos"), self.url("mantenimiento_nuevo"),
            self.url("mantenimiento_editar", servicio.pk), self.url("mantenimiento_eliminar", servicio.pk),
            self.url("recargas"), self.url("recarga_nueva"),
            self.url("recarga_editar", recarga.pk), self.url("recarga_eliminar", recarga.pk),
            self.url("recordatorios"), self.url("recordatorio_nuevo"),
            self.url("recordatorio_editar", recordatorio.pk), self.url("recordatorio_eliminar", recordatorio.pk),
        ]

    def test_anonimo_y_personal(self):
        urls = self.todas_las_urls()
        operador, administrador = entrar(crear_operador()), entrar(crear_administrador())
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302, url)
            self.assertEqual(operador.get(url).status_code, 403, url)
            self.assertEqual(administrador.get(url).status_code, 403, url)

    def test_el_dueno_ve_todo(self):
        for url in self.todas_las_urls():
            self.assertEqual(self.c.get(url).status_code, 200, url)

    def test_otro_cliente_recibe_404(self):
        urls = self.todas_las_urls()
        ajeno, _ = vehiculo_de_prueba("ajeno@example.com")
        otro = entrar(ajeno)
        for url in urls:
            self.assertEqual(otro.get(url).status_code, 404, url)
        self.assertEqual(otro.post(self.url("mantenimiento_nuevo"), self.datos_servicio()).status_code, 404)
        self.assertEqual(otro.post(self.url("recordatorios_sugeridos")).status_code, 404)
        self.assertFalse(Mantenimiento.objects.filter(kilometraje=10000, taller="Taller Central").exists())

    def test_un_registro_no_se_abre_desde_otro_vehiculo(self):
        servicio = self.servicio()
        otro = self.segundo_vehiculo()
        self.assertEqual(self.c.get(self.url("mantenimiento_editar", servicio.pk, vehiculo=otro)).status_code, 404)
        self.assertEqual(self.c.post(self.url("mantenimiento_eliminar", servicio.pk, vehiculo=otro)).status_code, 404)
        self.assertTrue(Mantenimiento.objects.filter(pk=servicio.pk).exists())

    def test_detalle_del_vehiculo_enlaza_al_control(self):
        self.assertContains(self.c.get(reverse("customer:vehiculo_detalle", args=[self.vehiculo.pk])), self.url("control"))


class ServiciosVistasTests(Base):
    def test_crear_y_listar(self):
        respuesta = self.c.post(self.url("mantenimiento_nuevo"), self.datos_servicio())
        self.assertRedirects(respuesta, self.url("mantenimientos"), fetch_redirect_response=False)
        m = Mantenimiento.objects.get()
        self.assertEqual((m.vehiculo, m.kilometraje, m.costo), (self.vehiculo, 10000, Decimal("45.50")))
        lista = self.c.get(self.url("mantenimientos"))
        self.assertContains(lista, "Cambio de aceite y filtro")
        self.assertContains(lista, "10 000 km")
        self.assertContains(lista, "$45.50")
        self.assertContains(lista, "Taller Central")

    def test_formulario_nuevo_trae_la_fecha_de_hoy(self):
        self.assertContains(self.c.get(self.url("mantenimiento_nuevo")), f'value="{self.hoy.isoformat()}"')

    def test_en_millas(self):
        cliente = self.usuario.cliente
        cliente.unidad_distancia = "MI"
        cliente.save()
        self.c.post(self.url("mantenimiento_nuevo"), self.datos_servicio(kilometraje="5000"))
        self.assertEqual(Mantenimiento.objects.get().kilometraje, 8047)
        self.assertContains(self.c.get(self.url("mantenimientos")), "5 000 mi")
        editar = self.c.get(self.url("mantenimiento_editar", Mantenimiento.objects.get().pk))
        self.assertContains(editar, 'value="5000"')
        self.assertContains(editar, "Kilometraje (mi)")

    def test_invalido(self):
        for cambios in (
            {"fecha": (self.hoy + timedelta(days=10)).isoformat()},
            {"kilometraje": "-5"},
            {"kilometraje": "99999999"},
            {"tipo": "inventado"},
            {"costo": "-3"},
            {"fecha": ""},
        ):
            respuesta = self.c.post(self.url("mantenimiento_nuevo"), self.datos_servicio(**cambios))
            self.assertEqual(respuesta.status_code, 400, cambios)
        self.assertFalse(Mantenimiento.objects.exists())

    def test_editar(self):
        servicio = self.servicio()
        respuesta = self.c.post(
            self.url("mantenimiento_editar", servicio.pk), self.datos_servicio(tipo="frenos", kilometraje="12000", costo="")
        )
        self.assertRedirects(respuesta, self.url("mantenimientos"), fetch_redirect_response=False)
        servicio.refresh_from_db()
        self.assertEqual((servicio.tipo, servicio.kilometraje, servicio.costo), ("frenos", 12000, None))

    def test_eliminar_pide_confirmacion(self):
        servicio = self.servicio()
        self.assertContains(self.c.get(self.url("mantenimiento_eliminar", servicio.pk)), "¿Eliminar este registro?")
        self.assertTrue(Mantenimiento.objects.exists())
        respuesta = self.c.post(self.url("mantenimiento_eliminar", servicio.pk))
        self.assertRedirects(respuesta, self.url("mantenimientos"), fetch_redirect_response=False)
        self.assertFalse(Mantenimiento.objects.exists())

    def test_filtro_por_servicio(self):
        self.servicio(tipo="aceite")
        self.servicio(tipo="frenos", kilometraje=11000, notas="Pastillas delanteras")
        lista = self.c.get(self.url("mantenimientos"), {"tipo": "frenos"})
        self.assertContains(lista, "Pastillas delanteras")
        self.assertNotContains(lista, "Cambio de aceite y filtro</td>")


class RecargasVistasTests(Base):
    def test_crear_y_listar(self):
        respuesta = self.c.post(self.url("recarga_nueva"), self.datos_recarga(costo="32.10"))
        self.assertRedirects(respuesta, self.url("recargas"), fetch_redirect_response=False)
        r = Recarga.objects.get()
        self.assertEqual((r.litros, r.kilometraje, r.costo, r.tanque_lleno), (Decimal("30.00"), 5000, Decimal("32.10"), True))
        lista = self.c.get(self.url("recargas"))
        self.assertContains(lista, "30.00 L")
        self.assertContains(lista, "Lleno")

    def test_tanque_parcial(self):
        datos = self.datos_recarga()
        del datos["tanque_lleno"]
        self.c.post(self.url("recarga_nueva"), datos)
        self.assertFalse(Recarga.objects.get().tanque_lleno)
        self.assertContains(self.c.get(self.url("recargas")), "Parcial")

    def test_en_galones(self):
        cliente = self.usuario.cliente
        cliente.unidad_volumen = "GAL"
        cliente.save()
        self.c.post(self.url("recarga_nueva"), self.datos_recarga(litros="10"))
        self.assertEqual(Recarga.objects.get().litros, Decimal("37.85"))
        self.assertContains(self.c.get(self.url("recargas")), "10.00 gal")
        self.assertContains(self.c.get(self.url("recarga_editar", Recarga.objects.get().pk)), "Cantidad (gal)")

    def test_invalido(self):
        for cambios in ({"litros": "0"}, {"litros": "-4"}, {"litros": "5000"}, {"kilometraje": ""}, {"fecha": "2999-01-01"}):
            self.assertEqual(self.c.post(self.url("recarga_nueva"), self.datos_recarga(**cambios)).status_code, 400, cambios)
        self.assertFalse(Recarga.objects.exists())

    def test_editar_y_eliminar(self):
        recarga = self.recarga(5000, 30)
        self.c.post(self.url("recarga_editar", recarga.pk), self.datos_recarga(litros="33.5"))
        recarga.refresh_from_db()
        self.assertEqual(recarga.litros, Decimal("33.50"))
        self.c.post(self.url("recarga_eliminar", recarga.pk))
        self.assertFalse(Recarga.objects.exists())


class ControlPaginaTests(Base):
    def test_vacio(self):
        pagina = self.c.get(self.url("control"))
        self.assertContains(pagina, "Aún no tienes recordatorios")
        self.assertContains(pagina, "Sin datos")
        self.assertContains(pagina, "Todavía no registras servicios")

    def test_rendimiento_y_gastos(self):
        self.recarga(1000, 40)
        self.recarga(1400, 40, costo=Decimal("50"))
        self.servicio(costo=Decimal("30"), kilometraje=1400)
        pagina = self.c.get(self.url("control"))
        self.assertContains(pagina, "10.0 km/L")
        self.assertContains(pagina, "$80.00")
        self.assertContains(pagina, "1 400 km")

    def test_rendimiento_en_millas_y_galones(self):
        cliente = self.usuario.cliente
        cliente.unidad_distancia, cliente.unidad_volumen = "MI", "GAL"
        cliente.save()
        self.recarga(1000, 40)
        self.recarga(1400, 40)
        self.assertContains(self.c.get(self.url("control")), "23.5 mi/gal")

    def test_muestra_vencidos_y_proximos(self):
        Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="aceite", cada_km=5000, cada_dias=180)
        Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="frenos", cada_km=20000, cada_dias=None)
        self.servicio(tipo="aceite", kilometraje=1000, fecha=self.hoy - timedelta(days=200))
        self.servicio(tipo="frenos", kilometraje=1000)
        pagina = self.c.get(self.url("control"))
        self.assertContains(pagina, "1 vencido")
        self.assertContains(pagina, "pasado por 20 días")
        self.assertContains(pagina, "Al día")

    def test_no_muestra_lo_de_otro_vehiculo(self):
        otro = self.segundo_vehiculo()
        Mantenimiento.objects.create(vehiculo=otro, tipo="bujias", fecha=self.hoy, kilometraje=777)
        self.assertNotContains(self.c.get(self.url("control")), "Bujías")
        self.assertContains(self.c.get(self.url("control", vehiculo=otro)), "Bujías")


class RecordatoriosVistasTests(Base):
    def datos(self, **cambios):
        datos = {"tipo": "aceite", "cada_km": "5000", "cada_dias": "180", "activo": "on"}
        datos.update(cambios)
        return datos

    def test_crear_y_ver(self):
        respuesta = self.c.post(self.url("recordatorio_nuevo"), self.datos())
        self.assertRedirects(respuesta, self.url("recordatorios"), fetch_redirect_response=False)
        r = Recordatorio.objects.get()
        self.assertEqual((r.vehiculo, r.cada_km, r.cada_dias, r.activo), (self.vehiculo, 5000, 180, True))
        pagina = self.c.get(self.url("recordatorios"))
        self.assertContains(pagina, "5 000 km o 180 días")
        self.assertContains(pagina, "Sin servicio registrado")

    def test_en_millas(self):
        cliente = self.usuario.cliente
        cliente.unidad_distancia = "MI"
        cliente.save()
        self.c.post(self.url("recordatorio_nuevo"), self.datos(cada_km="3000", cada_dias=""))
        self.assertEqual(Recordatorio.objects.get().cada_km, 4828)
        self.assertContains(self.c.get(self.url("recordatorios")), "3 000 mi")

    def test_invalidos(self):
        for cambios in (
            {"cada_km": "", "cada_dias": ""},
            {"cada_km": "10"},
            {"cada_km": "999999"},
            {"cada_dias": "5000"},
            {"tipo": "otro"},
        ):
            self.assertEqual(self.c.post(self.url("recordatorio_nuevo"), self.datos(**cambios)).status_code, 400, cambios)
        self.assertFalse(Recordatorio.objects.exists())

    def test_repetido(self):
        self.c.post(self.url("recordatorio_nuevo"), self.datos())
        respuesta = self.c.post(self.url("recordatorio_nuevo"), self.datos(cada_km="8000"))
        self.assertContains(respuesta, "Ya hay un recordatorio", status_code=400)
        self.assertEqual(Recordatorio.objects.count(), 1)

    def test_editar_pausar_y_eliminar(self):
        recordatorio = Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="aceite", cada_km=5000)
        datos = self.datos(cada_km="6000", cada_dias="")
        del datos["activo"]
        self.c.post(self.url("recordatorio_editar", recordatorio.pk), datos)
        recordatorio.refresh_from_db()
        self.assertEqual((recordatorio.cada_km, recordatorio.activo), (6000, False))
        self.assertContains(self.c.get(self.url("recordatorios")), "Pausado")
        self.assertNotContains(self.c.get(self.url("control")), "Pausado")
        self.c.post(self.url("recordatorio_eliminar", recordatorio.pk))
        self.assertFalse(Recordatorio.objects.exists())

    def test_plan_sugerido(self):
        respuesta = self.c.post(self.url("recordatorios_sugeridos"), follow=True)
        self.assertContains(respuesta, "recordatorios sugeridos")
        total = Recordatorio.objects.filter(vehiculo=self.vehiculo).count()
        self.assertGreaterEqual(total, 5)
        self.assertContains(self.c.post(self.url("recordatorios_sugeridos"), follow=True), "Ya tiene todos")
        self.assertEqual(Recordatorio.objects.filter(vehiculo=self.vehiculo).count(), total)

    def test_el_plan_sugerido_solo_acepta_post(self):
        self.assertEqual(self.c.get(self.url("recordatorios_sugeridos")).status_code, 405)
