from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.movil.tests.utiles import ApiTestCase


class ControlBase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.token = self.iniciar(self.usuario)
        self.base = f"vehiculos/{self.vehiculo.pk}/"
        self.hoy = timezone.localdate().isoformat()

    def servicio(self, **cambios):
        datos = {"tipo": "aceite", "fecha": self.hoy, "kilometraje": 10000, "costo": "45.50", "taller": "Taller Sur"}
        datos.update(cambios)
        return datos

    def recarga(self, **cambios):
        datos = {"fecha": self.hoy, "kilometraje": 10000, "litros": "30.5", "costo": "35.00", "tanque_lleno": True}
        datos.update(cambios)
        return datos


class ServiciosTests(ControlBase):
    def test_exige_sesion_y_es_del_dueno(self):
        self.assertError(self.GET(self.base + "servicios/"), 401, "no_autenticado")
        _, otro = vehiculo_de_prueba("otro@example.com")
        self.assertError(self.GET(f"vehiculos/{otro.pk}/servicios/", self.token), 404, "no_encontrado")
        self.assertError(self.POST(f"vehiculos/{otro.pk}/servicios/", self.servicio(), self.token), 404, "no_encontrado")

    def test_crear(self):
        r = self.POST(self.base + "servicios/", self.servicio(), self.token)
        self.assertEqual(r.status_code, 201, r.content)
        datos = r.json()
        self.assertEqual(datos["registro"]["tipo"], "aceite")
        self.assertEqual(datos["registro"]["tipo_texto"], "Cambio de aceite y filtro")
        self.assertEqual(datos["registro"]["kilometraje"], 10000)
        self.assertEqual(datos["registro"]["taller"], "Taller Sur")
        self.assertEqual(datos["valores"]["kilometraje"], 10000)
        self.assertEqual(datos["valores"]["fecha"], self.hoy)
        servicio = Mantenimiento.objects.get()
        self.assertEqual((servicio.vehiculo, servicio.costo), (self.vehiculo, Decimal("45.50")))

    def test_las_millas_se_guardan_en_kilometros(self):
        self.usuario.cliente.unidad_distancia = "MI"
        self.usuario.cliente.save()
        r = self.POST(self.base + "servicios/", self.servicio(kilometraje=100), self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Mantenimiento.objects.get().kilometraje, 161)
        self.assertEqual(r.json()["registro"]["kilometraje"], 161)
        self.assertEqual(r.json()["valores"]["kilometraje"], 100)
        self.assertIn("100", r.json()["registro"]["km_texto"])

    def test_datos_invalidos(self):
        r = self.POST(self.base + "servicios/", {"tipo": "volar", "fecha": "mañana", "kilometraje": -5}, self.token)
        error = self.assertError(r, 400, "datos_invalidos")
        for campo in ("tipo", "fecha", "kilometraje"):
            self.assertIn(campo, error["campos"])
        self.assertFalse(Mantenimiento.objects.exists())

    def test_una_fecha_futura_se_rechaza(self):
        futura = (timezone.localdate() + timedelta(days=10)).isoformat()
        r = self.POST(self.base + "servicios/", self.servicio(fecha=futura), self.token)
        self.assertEqual(r.status_code, 400, r.content)
        self.assertFalse(Mantenimiento.objects.exists())

    def test_lista_paginada_y_filtrada(self):
        for n in range(30):
            self.POST(self.base + "servicios/", self.servicio(kilometraje=1000 + n, tipo="aceite" if n % 2 else "frenos"), self.token)
        r = self.GET(self.base + "servicios/", self.token)
        pagina = r.json()
        self.assertEqual((pagina["total"], len(pagina["resultados"]), pagina["hay_mas"]), (30, 25, True))
        self.assertEqual(pagina["resultados"][0]["kilometraje"], 1029)
        r = self.GET(self.base + "servicios/", self.token, {"tipo": "frenos"})
        self.assertEqual(r.json()["total"], 15)
        r = self.GET(self.base + "servicios/", self.token, {"tipo": "no-existe"})
        self.assertEqual(r.json()["total"], 30)

    def test_detalle_y_edicion_parcial(self):
        creado = self.POST(self.base + "servicios/", self.servicio(), self.token).json()["registro"]
        ruta = f"{self.base}servicios/{creado['id']}/"
        self.assertEqual(self.GET(ruta, self.token).json()["registro"]["taller"], "Taller Sur")
        r = self.PATCH(ruta, {"costo": "60"}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        servicio = Mantenimiento.objects.get()
        self.assertEqual(servicio.costo, Decimal("60.00"))
        self.assertEqual((servicio.tipo, servicio.kilometraje, servicio.taller), ("aceite", 10000, "Taller Sur"))
        r = self.PUT(ruta, {"tipo": "frenos", "kilometraje": 10500}, self.token)
        self.assertEqual(r.json()["registro"]["tipo"], "frenos")
        self.assertEqual(Mantenimiento.objects.get().kilometraje, 10500)

    def test_editar_con_datos_invalidos_no_cambia_nada(self):
        creado = self.POST(self.base + "servicios/", self.servicio(), self.token).json()["registro"]
        r = self.PATCH(f"{self.base}servicios/{creado['id']}/", {"kilometraje": "abc"}, self.token)
        self.assertError(r, 400, "datos_invalidos")
        self.assertEqual(Mantenimiento.objects.get().kilometraje, 10000)

    def test_eliminar_con_delete_y_con_post(self):
        a = self.POST(self.base + "servicios/", self.servicio(), self.token).json()["registro"]["id"]
        b = self.POST(self.base + "servicios/", self.servicio(kilometraje=20000), self.token).json()["registro"]["id"]
        self.assertEqual(self.DELETE(f"{self.base}servicios/{a}/", self.token).json(), {"ok": True})
        self.assertEqual(self.POST(f"{self.base}servicios/{b}/eliminar/", {}, self.token).json(), {"ok": True})
        self.assertFalse(Mantenimiento.objects.exists())
        self.assertError(self.DELETE(f"{self.base}servicios/{a}/", self.token), 404, "no_encontrado")

    def test_no_se_toca_lo_de_otro_vehiculo(self):
        otro_usuario, otro = vehiculo_de_prueba("otro@example.com")
        ajeno = Mantenimiento.objects.create(vehiculo=otro, tipo="aceite", fecha=timezone.localdate(), kilometraje=5)
        ruta = f"{self.base}servicios/{ajeno.pk}/"
        self.assertError(self.GET(ruta, self.token), 404, "no_encontrado")
        self.assertError(self.PATCH(ruta, {"costo": "1"}, self.token), 404, "no_encontrado")
        self.assertError(self.DELETE(ruta, self.token), 404, "no_encontrado")
        self.assertError(self.POST(ruta + "eliminar/", {}, self.token), 404, "no_encontrado")
        self.assertTrue(Mantenimiento.objects.filter(pk=ajeno.pk).exists())

    def test_valores_iniciales_del_formulario_nuevo(self):
        r = self.GET(self.base + "servicios/nuevo/", self.token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["valores"]["fecha"], self.hoy)
        self.assertNotIn("kilometraje", r.json()["valores"])
        type(self.vehiculo).objects.filter(pk=self.vehiculo.pk).update(odometro_km=45000, odometro_en=timezone.now())
        self.assertEqual(self.GET(self.base + "servicios/nuevo/", self.token).json()["valores"]["kilometraje"], 45000)

    def test_las_rutas_de_eliminar_solo_aceptan_post(self):
        creado = self.POST(self.base + "servicios/", self.servicio(), self.token).json()["registro"]
        r = self.GET(f"{self.base}servicios/{creado['id']}/eliminar/", self.token)
        self.assertError(r, 405, "metodo_no_permitido")


class RecargasTests(ControlBase):
    def test_crear_y_listar(self):
        r = self.POST(self.base + "recargas/", self.recarga(), self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Decimal(r.json()["registro"]["litros"]), Decimal("30.5"))
        self.assertTrue(r.json()["registro"]["tanque_lleno"])
        lista = self.GET(self.base + "recargas/", self.token).json()
        self.assertEqual(lista["total"], 1)
        self.assertIn("litros_texto", lista["resultados"][0])

    def test_los_galones_se_guardan_en_litros(self):
        self.usuario.cliente.unidad_volumen = "GAL"
        self.usuario.cliente.save()
        r = self.POST(self.base + "recargas/", self.recarga(litros="10"), self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Recarga.objects.get().litros, Decimal("37.85"))
        self.assertEqual(Decimal(r.json()["valores"]["litros"]), Decimal("10.00"))

    def test_cantidad_invalida(self):
        for litros in ("0", "-3", "abc", "100000"):
            with self.subTest(litros=litros):
                r = self.POST(self.base + "recargas/", self.recarga(litros=litros), self.token)
                error = self.assertError(r, 400, "datos_invalidos")
                self.assertIn("litros", error["campos"])
        self.assertFalse(Recarga.objects.exists())

    def test_tanque_lleno_ausente_cuenta_como_falso(self):
        datos = self.recarga()
        datos.pop("tanque_lleno")
        r = self.POST(self.base + "recargas/", datos, self.token)
        self.assertFalse(r.json()["registro"]["tanque_lleno"])

    def test_editar_y_eliminar(self):
        creado = self.POST(self.base + "recargas/", self.recarga(), self.token).json()["registro"]
        ruta = f"{self.base}recargas/{creado['id']}/"
        r = self.PATCH(ruta, {"tanque_lleno": False}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(Recarga.objects.get().tanque_lleno)
        self.assertEqual(Recarga.objects.get().litros, Decimal("30.500"))
        self.assertEqual(self.POST(ruta + "eliminar/", {}, self.token).status_code, 200)
        self.assertFalse(Recarga.objects.exists())

    def test_el_resumen_de_control_calcula_el_rendimiento(self):
        self.POST(self.base + "recargas/", self.recarga(kilometraje=1000, litros="40"), self.token)
        self.POST(self.base + "recargas/", self.recarga(kilometraje=1400, litros="40"), self.token)
        r = self.GET(self.base + "control/", self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()
        self.assertEqual(len(datos["tramos"]), 1)
        self.assertEqual(datos["tramos"][0]["km"], 400)
        self.assertEqual(datos["consumo_promedio"], "10.0 km/L")
        self.assertEqual(datos["kilometraje"]["km"], 1400)
        self.assertEqual(datos["kilometraje"]["origen"], "manual")
        self.assertEqual(len(datos["recargas"]), 2)
        self.assertEqual(Decimal(datos["gastos"]["combustible"]), Decimal("70"))
        self.assertEqual(datos["gastos"]["combustible_texto"], "$70.00")


class RecordatoriosTests(ControlBase):
    def test_crear_y_ver_el_estado(self):
        r = self.POST(self.base + "recordatorios/", {"tipo": "aceite", "cada_km": 5000, "cada_dias": 180}, self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["registro"]["cada_km"], 5000)
        lista = self.GET(self.base + "recordatorios/", self.token).json()["recordatorios"]
        self.assertEqual(len(lista), 1)
        self.assertEqual(lista[0]["tipo"], "aceite")
        self.assertEqual(lista[0]["estado"], "sin_registro")
        self.assertEqual(lista[0]["cada_texto"], "5 000 km o 180 días")

    def test_pide_algun_intervalo(self):
        r = self.POST(self.base + "recordatorios/", {"tipo": "aceite"}, self.token)
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("cada", error["mensaje"].lower())
        self.assertFalse(Recordatorio.objects.exists())

    def test_uno_por_tipo(self):
        self.POST(self.base + "recordatorios/", {"tipo": "aceite", "cada_km": 5000}, self.token)
        r = self.POST(self.base + "recordatorios/", {"tipo": "aceite", "cada_dias": 90}, self.token)
        self.assertError(r, 400, "regla_negocio")
        self.assertEqual(Recordatorio.objects.count(), 1)

    def test_no_se_ofrece_el_tipo_otro(self):
        r = self.POST(self.base + "recordatorios/", {"tipo": "otro", "cada_km": 5000}, self.token)
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("tipo", error["campos"])

    def test_editar_pausar_y_eliminar(self):
        creado = self.POST(self.base + "recordatorios/", {"tipo": "frenos", "cada_km": 20000}, self.token).json()["registro"]
        ruta = f"{self.base}recordatorios/{creado['id']}/"
        r = self.PATCH(ruta, {"activo": False}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        recordatorio = Recordatorio.objects.get()
        self.assertFalse(recordatorio.activo)
        self.assertEqual(recordatorio.cada_km, 20000)
        self.assertEqual(self.DELETE(ruta, self.token).status_code, 200)
        self.assertFalse(Recordatorio.objects.exists())

    def test_las_millas_en_los_intervalos(self):
        self.usuario.cliente.unidad_distancia = "MI"
        self.usuario.cliente.save()
        r = self.POST(self.base + "recordatorios/", {"tipo": "aceite", "cada_km": 3000}, self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Recordatorio.objects.get().cada_km, 4828)
        self.assertEqual(r.json()["valores"]["cada_km"], 3000)

    def test_plan_sugerido(self):
        r = self.POST(self.base + "recordatorios/sugeridos/", {}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["creados"], 6)
        self.assertEqual(Recordatorio.objects.count(), 6)
        r = self.POST(self.base + "recordatorios/sugeridos/", {}, self.token)
        self.assertEqual(r.json()["creados"], 0)
        self.assertEqual(self.GET(self.base + "recordatorios/sugeridos/", self.token).status_code, 405)

    def test_un_servicio_registrado_deja_al_dia_el_recordatorio(self):
        self.POST(self.base + "recordatorios/", {"tipo": "aceite", "cada_km": 5000}, self.token)
        self.POST(self.base + "servicios/", self.servicio(kilometraje=10000), self.token)
        r = self.GET(self.base + "control/", self.token)
        estado = r.json()["recordatorios"][0]
        self.assertEqual(estado["estado"], "al_dia")
        self.assertEqual(estado["proximo_km"], 15000)
        self.assertEqual(r.json()["vencidos"], 0)

    def test_los_datos_de_otro_vehiculo_no_se_mezclan(self):
        _, otro = vehiculo_de_prueba("otro@example.com")
        Recordatorio.objects.create(vehiculo=otro, tipo="aceite", cada_km=5000)
        self.assertEqual(self.GET(self.base + "recordatorios/", self.token).json()["recordatorios"], [])
        self.assertError(self.GET(f"vehiculos/{otro.pk}/recordatorios/", self.token), 404, "no_encontrado")
