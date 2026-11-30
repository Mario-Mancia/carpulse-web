from apps.movil.serializadores import destino_de
from apps.movil.tests.utiles import ApiTestCase
from apps.notificaciones.models import Notificacion, TipoNotificacion
from apps.notificaciones.tests.utiles import aviso
from apps.usuarios.tests.utiles import crear_cliente


class NotificacionesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.usuario, self.token = self.cliente_con_token()

    def test_exige_sesion(self):
        self.assertError(self.GET("notificaciones/"), 401, "no_autenticado")
        self.assertError(self.GET("notificaciones/contador/"), 401, "no_autenticado")
        self.assertError(self.POST("notificaciones/leer-todas/", {}), 401, "no_autenticado")

    def test_lista_solo_las_propias(self):
        propia = aviso(self.usuario, 1)
        aviso(crear_cliente("otro@example.com"), 2)
        r = self.GET("notificaciones/", self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()
        self.assertEqual([n["id"] for n in datos["resultados"]], [propia.pk])
        self.assertEqual(datos["no_leidas"], 1)
        self.assertEqual(datos["filtro"], "todas")
        n = datos["resultados"][0]
        self.assertEqual(n["titulo"], "Aviso 1")
        self.assertFalse(n["leida"])
        self.assertIsNone(n["leida_en"])
        self.assertEqual(n["destino"], {"pantalla": "inicio", "id": None})
        self.assertTrue(n["icono"])

    def test_filtro_sin_leer(self):
        leida = aviso(self.usuario, 1)
        pendiente = aviso(self.usuario, 2)
        self.POST(f"notificaciones/{leida.pk}/leida/", {}, self.token)
        r = self.GET("notificaciones/", self.token, {"filtro": "sin_leer"})
        self.assertEqual([n["id"] for n in r.json()["resultados"]], [pendiente.pk])
        self.assertEqual(r.json()["filtro"], "sin_leer")
        todas = self.GET("notificaciones/", self.token).json()
        self.assertEqual(todas["total"], 2)

    def test_paginacion(self):
        for n in range(25):
            aviso(self.usuario, n)
        r = self.GET("notificaciones/", self.token).json()
        self.assertEqual((r["total"], len(r["resultados"]), r["hay_mas"]), (25, 20, True))
        r = self.GET("notificaciones/", self.token, {"pagina": 2}).json()
        self.assertEqual((len(r["resultados"]), r["hay_mas"]), (5, False))

    def test_contador(self):
        self.assertEqual(self.GET("notificaciones/contador/", self.token).json(), {"no_leidas": 0})
        aviso(self.usuario, 1)
        aviso(self.usuario, 2)
        aviso(crear_cliente("otro@example.com"), 3)
        self.assertEqual(self.GET("notificaciones/contador/", self.token).json(), {"no_leidas": 2})

    def test_marcar_leida(self):
        a = aviso(self.usuario, 1)
        aviso(self.usuario, 2)
        r = self.POST(f"notificaciones/{a.pk}/leida/", {}, self.token)
        self.assertEqual(r.json(), {"ok": True, "no_leidas": 1})
        a.refresh_from_db()
        self.assertIsNotNone(a.leida_en)
        # Repetirlo no falla.
        self.assertEqual(self.POST(f"notificaciones/{a.pk}/leida/", {}, self.token).status_code, 200)

    def test_un_aviso_ajeno_es_404(self):
        ajeno = aviso(crear_cliente("otro@example.com"), 1)
        self.assertError(self.POST(f"notificaciones/{ajeno.pk}/leida/", {}, self.token), 404, "no_encontrado")
        self.assertError(self.DELETE(f"notificaciones/{ajeno.pk}/eliminar/", self.token), 404, "no_encontrado")
        self.assertError(self.POST(f"notificaciones/{ajeno.pk}/eliminar/", {}, self.token), 404, "no_encontrado")
        ajeno.refresh_from_db()
        self.assertIsNone(ajeno.leida_en)

    def test_leer_todas(self):
        aviso(self.usuario, 1)
        aviso(self.usuario, 2)
        otro = aviso(crear_cliente("otro@example.com"), 3)
        r = self.POST("notificaciones/leer-todas/", {}, self.token)
        self.assertEqual(r.json(), {"ok": True, "marcadas": 2, "no_leidas": 0})
        otro.refresh_from_db()
        self.assertIsNone(otro.leida_en)
        self.assertEqual(self.POST("notificaciones/leer-todas/", {}, self.token).json()["marcadas"], 0)

    def test_eliminar_con_delete_y_con_post(self):
        a = aviso(self.usuario, 1)
        b = aviso(self.usuario, 2)
        r = self.DELETE(f"notificaciones/{a.pk}/eliminar/", self.token)
        self.assertEqual(r.json(), {"ok": True, "no_leidas": 1})
        self.assertEqual(self.POST(f"notificaciones/{b.pk}/eliminar/", {}, self.token).json(), {"ok": True, "no_leidas": 0})
        self.assertFalse(Notificacion.objects.filter(usuario=self.usuario).exists())
        self.assertError(self.DELETE(f"notificaciones/{a.pk}/eliminar/", self.token), 404, "no_encontrado")

    def test_el_destino_traduce_los_enlaces_de_la_web(self):
        casos = {
            "/cliente/soporte/7/": {"pantalla": "ticket", "id": 7},
            "/cliente/vehiculos/3/control/recordatorios/": {"pantalla": "recordatorios", "id": 3},
            "/cliente/vehiculos/3/alertas/": {"pantalla": "alertas", "id": 3},
            "/cliente/vehiculos/3/": {"pantalla": "vehiculo", "id": 3},
            "/cliente/vehiculos/3/control/": {"pantalla": "vehiculo", "id": 3},
            "/cliente/": {"pantalla": "inicio", "id": None},
            "": {"pantalla": "inicio", "id": None},
            None: {"pantalla": "inicio", "id": None},
            "https://ejemplo.com/cliente/soporte/9/": {"pantalla": "inicio", "id": None},
        }
        for enlace, esperado in casos.items():
            with self.subTest(enlace=enlace):
                self.assertEqual(destino_de(enlace), esperado)

    def test_el_destino_llega_en_la_lista(self):
        aviso(self.usuario, 1, tipo=TipoNotificacion.TICKET, enlace="/cliente/soporte/12/")
        n = self.GET("notificaciones/", self.token).json()["resultados"][0]
        self.assertEqual(n["destino"], {"pantalla": "ticket", "id": 12})
        self.assertEqual(n["tipo"], "ticket")
