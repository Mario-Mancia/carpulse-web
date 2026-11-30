from apps.movil.tests.utiles import ApiTestCase
from apps.usuarios.models import Usuario


class CuentaTests(ApiTestCase):
    def test_exige_sesion(self):
        self.assertError(self.GET("cuenta/"), 401, "no_autenticado")

    def test_datos_de_la_cuenta(self):
        usuario, token = self.cliente_con_token()
        r = self.GET("cuenta/", token)
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual(datos["usuario"]["correo"], usuario.correo)
        self.assertEqual(datos["cliente"]["nombres"], "Carla")
        self.assertTrue(datos["tiene_password"])
        self.assertFalse(datos["google_vinculado"])

    def test_cambiar_solo_las_unidades(self):
        usuario, token = self.cliente_con_token()
        r = self.PATCH("cuenta/", {"unidad_distancia": "MI", "unidad_volumen": "GAL"}, token)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["cliente"]["unidad_distancia"], "MI")
        usuario.cliente.refresh_from_db()
        self.assertEqual(usuario.cliente.unidad_volumen, "GAL")
        self.assertEqual(usuario.cliente.nombres, "Carla")
        self.assertTrue(usuario.cliente.notificar_correo)

    def test_cambiar_el_nombre_actualiza_tambien_la_cuenta(self):
        usuario, token = self.cliente_con_token()
        r = self.PUT("cuenta/", {"nombres": "Carlota", "apellidos": "Pérez Ruiz", "telefono": "7000-1111"}, token)
        self.assertEqual(r.status_code, 200, r.content)
        usuario = Usuario.objects.get(pk=usuario.pk)
        self.assertEqual(usuario.nombres, "Carlota")
        self.assertEqual(usuario.telefono, "7000-1111")
        self.assertEqual(r.json()["usuario"]["nombres"], "Carlota")

    def test_apagar_los_avisos_por_correo(self):
        usuario, token = self.cliente_con_token()
        self.PATCH("cuenta/", {"notificar_correo": False}, token)
        usuario.cliente.refresh_from_db()
        self.assertFalse(usuario.cliente.notificar_correo)
        self.PATCH("cuenta/", {"unidad_distancia": "MI"}, token)
        usuario.cliente.refresh_from_db()
        self.assertFalse(usuario.cliente.notificar_correo)

    def test_datos_invalidos(self):
        _, token = self.cliente_con_token()
        r = self.PATCH("cuenta/", {"unidad_distancia": "PARSEC", "nombres": ""}, token)
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("unidad_distancia", error["campos"])
        self.assertIn("nombres", error["campos"])

    def test_no_se_puede_cambiar_el_correo_ni_otros_datos_de_la_cuenta(self):
        usuario, token = self.cliente_con_token()
        self.PATCH("cuenta/", {"correo": "otro@example.com", "is_staff": True}, token)
        usuario = Usuario.objects.get(pk=usuario.pk)
        self.assertEqual(usuario.correo, "cliente@example.com")
        self.assertFalse(usuario.is_staff)
