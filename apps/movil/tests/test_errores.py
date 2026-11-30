from unittest.mock import patch

from django.test import Client

from apps.movil.tests.utiles import ApiTestCase


class ErroresTests(ApiTestCase):
    def test_una_ruta_que_no_existe_responde_json(self):
        r = self.GET("no-existe/")
        self.assertError(r, 404, "no_encontrado")
        self.assertEqual(r["Content-Type"], "application/json")

    def test_metodo_no_permitido(self):
        r = self.GET("auth/login/")
        self.assertError(r, 405, "metodo_no_permitido")
        self.assertIn("POST", r["Allow"])

    def test_json_invalido(self):
        r = Client().post("/api/movil/auth/login/", data="{", content_type="application/json")
        self.assertError(r, 400, "json_invalido")

    def test_el_cuerpo_debe_ser_un_objeto(self):
        r = Client().post("/api/movil/auth/login/", data="[1, 2]", content_type="application/json")
        self.assertError(r, 400, "json_invalido")

    def test_cuerpo_demasiado_grande(self):
        r = Client().post("/api/movil/auth/login/", data="x" * 70000, content_type="application/json")
        self.assertError(r, 413, "cuerpo_muy_grande")

    def test_no_exige_csrf(self):
        r = Client(enforce_csrf_checks=True).post(
            "/api/movil/auth/login/", data='{"correo": "a@b.com", "password": "x"}', content_type="application/json"
        )
        self.assertError(r, 401, "credenciales_invalidas")

    def test_sin_token(self):
        self.assertError(self.GET("vehiculos/"), 401, "no_autenticado")

    def test_token_mal_formado_o_inexistente(self):
        for encabezado in ("Token abc", "Bearer", "Bearer cpm_noexiste", "Bearer " + "a" * 500):
            with self.subTest(encabezado=encabezado):
                r = self.GET("vehiculos/", HTTP_AUTHORIZATION=encabezado)
                self.assertError(r, 401, "no_autenticado")

    def test_un_fallo_inesperado_responde_json(self):
        _, token = self.cliente_con_token()
        with patch("apps.movil.views.vehiculos.asegurar_vehiculos", side_effect=RuntimeError("boom")):
            with self.assertLogs("carpulse.movil", level="ERROR"):
                r = self.GET("vehiculos/", token)
        self.assertError(r, 500, "error_interno")

    def test_los_errores_de_formulario_traen_el_detalle_por_campo(self):
        r = self.POST("auth/login/", {"correo": "", "password": ""})
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("correo", error["campos"])
        self.assertIn("password", error["campos"])
        self.assertTrue(error["campos"]["correo"])
