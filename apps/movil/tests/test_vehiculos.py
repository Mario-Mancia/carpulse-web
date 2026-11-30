from apps.control.tests.utiles import vehiculo_de_prueba
from apps.dispositivos.models import Dispositivo
from apps.movil.tests.utiles import ApiTestCase
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta, tarjetas_nuevas
from apps.vehiculos.models import Vehiculo


class VehiculosTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()
        self.vehiculo = self.dispositivo.vehiculo
        self.token = self.iniciar(self.usuario)

    def test_exige_sesion(self):
        for ruta in ("vehiculos/", f"vehiculos/{self.vehiculo.pk}/", f"vehiculos/{self.vehiculo.pk}/alertas/",
                     f"vehiculos/{self.vehiculo.pk}/metricas/"):
            with self.subTest(ruta=ruta):
                self.assertError(self.GET(ruta), 401, "no_autenticado")

    def test_lista_solo_los_propios(self):
        cliente_con_dispositivo("otro@example.com")
        r = self.GET("vehiculos/", self.token)
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual([v["id"] for v in datos["vehiculos"]], [self.vehiculo.pk])
        self.assertEqual(datos["maximo"], 3)
        self.assertTrue(datos["puede_agregar"])
        self.assertEqual(datos["vehiculos"][0]["conteo"], {"criticas": 0, "advertencias": 0})
        self.assertEqual(datos["vehiculos"][0]["dispositivo"]["serial"], self.dispositivo.serial)

    def test_la_lista_cuenta_las_alertas_de_la_semana(self):
        crear_alerta(self.dispositivo, 1, severidad=2)
        crear_alerta(self.dispositivo, 2, severidad=1, tipo="volt")
        crear_alerta(self.dispositivo, 3, severidad=1, tipo="fuel")
        v = self.GET("vehiculos/", self.token).json()["vehiculos"][0]
        self.assertEqual(v["conteo"], {"criticas": 1, "advertencias": 2})

    def test_detalle(self):
        crear_alerta(self.dispositivo, 1, severidad=2)
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/", self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()
        for clave in ("vehiculo", "estado", "atencion", "lecturas", "estimaciones", "graficas", "alertas_recientes"):
            self.assertIn(clave, datos)
        self.assertEqual(datos["vehiculo"]["id"], self.vehiculo.pk)
        self.assertIn("monitores", datos["vehiculo"])
        self.assertEqual(datos["estado"]["nivel"], "critico")
        self.assertEqual(len(datos["alertas_recientes"]), 1)
        alerta = datos["alertas_recientes"][0]
        self.assertEqual(alerta["tipo"], "ect")
        self.assertEqual(alerta["severidad"], 2)
        self.assertTrue(alerta["titulo"])
        self.assertEqual(set(alerta["explicacion"]), {"que_significa", "que_hacer", "urgencia", "nivel"})
        self.assertEqual(set(datos["graficas"]), {"tipos", "alertas"})
        for grafica in datos["graficas"].values():
            self.assertIn("datos", grafica)
            self.assertNotIn("tabla", grafica)
            self.assertNotIn("series", grafica)

    def test_detalle_de_un_vehiculo_ajeno_es_404(self):
        _, otro = vehiculo_de_prueba("otro@example.com")
        self.assertError(self.GET(f"vehiculos/{otro.pk}/", self.token), 404, "no_encontrado")
        self.assertError(self.GET(f"vehiculos/{otro.pk}/alertas/", self.token), 404, "no_encontrado")
        self.assertError(self.GET(f"vehiculos/{otro.pk}/metricas/", self.token), 404, "no_encontrado")
        self.assertError(self.PATCH(f"vehiculos/{otro.pk}/", {"alias": "Mío"}, self.token), 404, "no_encontrado")

    def test_un_vehiculo_archivado_ya_no_aparece(self):
        Vehiculo.objects.filter(pk=self.vehiculo.pk).update(activo=False, dispositivo=None)
        self.assertEqual(self.GET("vehiculos/", self.token).json()["vehiculos"], [])
        self.assertError(self.GET(f"vehiculos/{self.vehiculo.pk}/", self.token), 404, "no_encontrado")

    def test_editar_algunos_datos(self):
        r = self.PATCH(f"vehiculos/{self.vehiculo.pk}/", {"alias": "Mi Corolla", "anio": 2008}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["vehiculo"]["alias"], "Mi Corolla")
        self.vehiculo.refresh_from_db()
        self.assertEqual((self.vehiculo.alias, self.vehiculo.anio), ("Mi Corolla", 2008))

    def test_editar_conserva_lo_que_no_se_envia(self):
        self.PATCH(f"vehiculos/{self.vehiculo.pk}/", {"marca": "Toyota", "modelo": "Corolla", "placa": "p123-456"}, self.token)
        self.PUT(f"vehiculos/{self.vehiculo.pk}/", {"alias": "Otro nombre"}, self.token)
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.alias, "Otro nombre")
        self.assertEqual((self.vehiculo.marca, self.vehiculo.modelo, self.vehiculo.placa), ("Toyota", "Corolla", "P123-456"))

    def test_editar_con_datos_invalidos(self):
        r = self.PATCH(f"vehiculos/{self.vehiculo.pk}/", {"anio": 1900, "alias": ""}, self.token)
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("anio", error["campos"])
        self.assertIn("alias", error["campos"])

    def test_no_se_puede_cambiar_el_dispositivo_ni_el_dueno(self):
        _, otro = vehiculo_de_prueba("otro@example.com")
        self.PATCH(
            f"vehiculos/{self.vehiculo.pk}/",
            {"alias": "X", "cliente": otro.cliente_id, "dispositivo": otro.dispositivo_id, "activo": False},
            self.token,
        )
        self.vehiculo.refresh_from_db()
        self.assertEqual(self.vehiculo.cliente, self.usuario.cliente)
        self.assertEqual(self.vehiculo.dispositivo_id, self.dispositivo.pk)
        self.assertTrue(self.vehiculo.activo)

    def test_alertas_paginadas_y_filtradas(self):
        for n in range(1, 31):
            crear_alerta(self.dispositivo, n, severidad=1 if n % 3 else 2, tipo="ect" if n % 2 else "volt")
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/alertas/", self.token)
        self.assertEqual(r.status_code, 200)
        pagina = r.json()
        self.assertEqual(pagina["total"], 30)
        self.assertEqual(len(pagina["resultados"]), 25)
        self.assertEqual((pagina["pagina"], pagina["paginas"], pagina["hay_mas"]), (1, 2, True))
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/alertas/", self.token, {"pagina": 2})
        self.assertEqual(len(r.json()["resultados"]), 5)
        self.assertFalse(r.json()["hay_mas"])
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/alertas/", self.token, {"severidad": 2})
        self.assertEqual(r.json()["total"], 10)
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/alertas/", self.token, {"tipo": "volt", "por_pagina": 5})
        self.assertEqual(r.json()["total"], 15)
        self.assertEqual(len(r.json()["resultados"]), 5)
        for alerta in r.json()["resultados"]:
            self.assertEqual(alerta["tipo"], "volt")

    def test_por_pagina_tiene_tope(self):
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/alertas/", self.token, {"por_pagina": 5000, "pagina": "x"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["pagina"], 1)

    def test_las_alertas_de_otro_vehiculo_no_se_mezclan(self):
        _, otro_dispositivo, _ = cliente_con_dispositivo("otro@example.com")
        crear_alerta(otro_dispositivo, 1)
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/alertas/", self.token)
        self.assertEqual(r.json()["total"], 0)

    def test_metricas(self):
        crear_alerta(self.dispositivo, 1, severidad=2)
        r = self.GET(f"vehiculos/{self.vehiculo.pk}/metricas/", self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()
        self.assertEqual(datos["dias"], 90)
        self.assertEqual([p["valor"] for p in datos["periodos"]], [30, 90, 365])
        self.assertEqual(datos["kpi"]["alertas"], 1)
        self.assertEqual(datos["kpi"]["criticas"], 1)
        self.assertEqual(set(datos["graficas"]), {"alertas", "tipos", "rendimiento", "gasto", "km"})
        self.assertTrue(datos["titular"])

    def test_metricas_con_periodo(self):
        self.assertEqual(self.GET(f"vehiculos/{self.vehiculo.pk}/metricas/", self.token, {"dias": 30}).json()["dias"], 30)
        self.assertEqual(self.GET(f"vehiculos/{self.vehiculo.pk}/metricas/", self.token, {"dias": 7}).json()["dias"], 90)
        self.assertEqual(self.GET(f"vehiculos/{self.vehiculo.pk}/metricas/", self.token, {"dias": "x"}).json()["dias"], 90)


class AgregarDispositivoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.usuario, self.dispositivo, _ = cliente_con_dispositivo()
        self.token = self.iniciar(self.usuario)
        self.tarjetas = tarjetas_nuevas(3)

    def test_vincula_otra_tarjeta(self):
        serial, codigo = self.tarjetas[0]
        r = self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": codigo}, self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["vehiculo"]["dispositivo"]["serial"], serial)
        self.assertEqual(Vehiculo.objects.filter(cliente=self.usuario.cliente, activo=True).count(), 2)
        self.assertEqual(self.GET("vehiculos/", self.token).json()["vehiculos"][1]["alias"], "Vehículo 2")

    def test_el_serial_se_normaliza(self):
        serial, codigo = self.tarjetas[0]
        r = self.POST("vehiculos/dispositivos/", {"serial": serial.lower(), "codigo": codigo}, self.token)
        self.assertEqual(r.status_code, 201, r.content)

    def test_codigo_incorrecto(self):
        serial, _ = self.tarjetas[0]
        r = self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": "AAAA-AAAA-AAAA"}, self.token)
        error = self.assertError(r, 400, "tarjeta_invalida")
        self.assertIn("codigo", error["campos"])
        self.assertIsNone(Dispositivo.objects.get(serial=serial).cliente)

    def test_tarjeta_ya_usada(self):
        serial, codigo = self.tarjetas[0]
        self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": codigo}, self.token)
        otro, token_otro = self.cliente_con_token("otro@example.com")
        r = self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": codigo}, token_otro)
        self.assertError(r, 400, "tarjeta_invalida")

    def test_maximo_de_vehiculos(self):
        for serial, codigo in self.tarjetas[:2]:
            self.assertEqual(self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": codigo}, self.token).status_code, 201)
        serial, codigo = self.tarjetas[2]
        r = self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": codigo}, self.token)
        self.assertError(r, 400, "regla_negocio")
        self.assertIsNone(Dispositivo.objects.get(serial=serial).cliente)
        self.assertFalse(self.GET("vehiculos/", self.token).json()["puede_agregar"])

    def test_se_frena_el_adivinar_codigos(self):
        serial, codigo = self.tarjetas[0]
        for _ in range(10):
            self.assertEqual(self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": "AAAA-AAAA-AAAA"}, self.token).status_code, 400)
        r = self.POST("vehiculos/dispositivos/", {"serial": serial, "codigo": codigo}, self.token)
        self.assertError(r, 429, "demasiados_intentos")

    def test_faltan_datos(self):
        error = self.assertError(self.POST("vehiculos/dispositivos/", {}, self.token), 400, "datos_invalidos")
        self.assertIn("serial", error["campos"])
