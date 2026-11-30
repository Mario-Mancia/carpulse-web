from datetime import timedelta

from django.contrib.auth.models import Group
from django.test import override_settings
from django.utils import timezone

from apps.movil.models import TokenMovil
from apps.movil.tests.utiles import ApiTestCase
from apps.usuarios.constants import ESTADO_PENDIENTE, ESTADO_SUSPENDIDO, GRUPO_OPERADOR
from apps.usuarios.models import Usuario
from apps.usuarios.tests.utiles import CLAVE, crear_administrador, crear_cliente, crear_operador, crear_superusuario


class LoginTests(ApiTestCase):
    def test_login_correcto(self):
        usuario = crear_cliente("carla@example.com")
        r = self.POST("auth/login/", {"correo": "carla@example.com", "password": CLAVE, "dispositivo": "Pixel 8"})
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertTrue(datos["token"].startswith("cpm_"))
        self.assertTrue(datos["expira_en"])
        self.assertEqual(datos["usuario"]["correo"], "carla@example.com")
        self.assertEqual(datos["usuario"]["nombres"], "Carla")
        self.assertEqual(datos["cliente"]["unidad_distancia"], "KM")
        registro = TokenMovil.objects.get(usuario=usuario)
        self.assertEqual(registro.dispositivo, "Pixel 8")
        self.assertNotEqual(registro.huella, datos["token"])
        usuario.refresh_from_db()
        self.assertIsNotNone(usuario.last_login)

    def test_el_correo_no_distingue_mayusculas_ni_espacios(self):
        crear_cliente("carla@example.com")
        r = self.POST("auth/login/", {"correo": "  Carla@Example.COM ", "password": CLAVE})
        self.assertEqual(r.status_code, 200)

    def test_contrasena_incorrecta_y_cuenta_inexistente_responden_igual(self):
        crear_cliente("carla@example.com")
        a = self.POST("auth/login/", {"correo": "carla@example.com", "password": "mala"})
        b = self.POST("auth/login/", {"correo": "nadie@example.com", "password": "mala"})
        self.assertError(a, 401, "credenciales_invalidas")
        self.assertError(b, 401, "credenciales_invalidas")
        self.assertEqual(a.json(), b.json())
        self.assertEqual(TokenMovil.objects.count(), 0)

    def test_se_bloquea_tras_varios_intentos_fallidos(self):
        crear_cliente("carla@example.com")
        for _ in range(5):
            r = self.POST("auth/login/", {"correo": "carla@example.com", "password": "mala"})
            self.assertEqual(r.status_code, 401)
        r = self.POST("auth/login/", {"correo": "carla@example.com", "password": CLAVE})
        self.assertError(r, 429, "demasiados_intentos")
        self.assertIn("Retry-After", r)

    def test_el_bloqueo_es_por_correo(self):
        crear_cliente("carla@example.com")
        crear_cliente("beto@example.com")
        for _ in range(5):
            self.POST("auth/login/", {"correo": "carla@example.com", "password": "mala"})
        r = self.POST("auth/login/", {"correo": "beto@example.com", "password": CLAVE})
        self.assertEqual(r.status_code, 200)

    def test_un_acceso_correcto_borra_los_fallos(self):
        crear_cliente("carla@example.com")
        for _ in range(4):
            self.POST("auth/login/", {"correo": "carla@example.com", "password": "mala"})
        self.assertEqual(self.POST("auth/login/", {"correo": "carla@example.com", "password": CLAVE}).status_code, 200)
        for _ in range(4):
            self.POST("auth/login/", {"correo": "carla@example.com", "password": "mala"})
        self.assertEqual(self.POST("auth/login/", {"correo": "carla@example.com", "password": CLAVE}).status_code, 200)

    def test_el_equipo_no_puede_entrar(self):
        for usuario in (crear_operador(), crear_administrador(), crear_superusuario()):
            with self.subTest(usuario=usuario.correo):
                r = self.POST("auth/login/", {"correo": usuario.correo, "password": CLAVE})
                self.assertError(r, 403, "rol_no_permitido")
        self.assertEqual(TokenMovil.objects.count(), 0)

    def test_el_equipo_con_clave_incorrecta_no_se_distingue(self):
        operador = crear_operador()
        r = self.POST("auth/login/", {"correo": operador.correo, "password": "mala"})
        self.assertError(r, 401, "credenciales_invalidas")

    def test_una_cuenta_sin_rol_de_cliente_no_entra(self):
        Usuario.objects.create_user(correo="sin@example.com", password=CLAVE, nombres="Sin", apellidos="Rol")
        r = self.POST("auth/login/", {"correo": "sin@example.com", "password": CLAVE})
        self.assertError(r, 403, "rol_no_permitido")

    def test_cuenta_pendiente_de_confirmar(self):
        crear_cliente("pendiente@example.com", estado_id=ESTADO_PENDIENTE)
        r = self.POST("auth/login/", {"correo": "pendiente@example.com", "password": CLAVE})
        self.assertError(r, 403, "correo_no_confirmado")

    def test_cuenta_suspendida(self):
        crear_cliente("susp@example.com", estado_id=ESTADO_SUSPENDIDO)
        r = self.POST("auth/login/", {"correo": "susp@example.com", "password": CLAVE})
        self.assertError(r, 403, "cuenta_no_habilitada")

    @override_settings(SESION_UNICA=True)
    def test_sesion_unica_cierra_la_anterior_del_celular(self):
        usuario = crear_cliente()
        primero = self.iniciar(usuario)
        segundo = self.iniciar(usuario)
        self.assertError(self.GET("auth/sesion/", primero), 401, "no_autenticado")
        self.assertEqual(self.GET("auth/sesion/", segundo).status_code, 200)

    @override_settings(SESION_UNICA=False)
    def test_sin_sesion_unica_conviven(self):
        usuario = crear_cliente()
        primero = self.iniciar(usuario)
        segundo = self.iniciar(usuario)
        self.assertEqual(self.GET("auth/sesion/", primero).status_code, 200)
        self.assertEqual(self.GET("auth/sesion/", segundo).status_code, 200)

    @override_settings(SESION_UNICA=True)
    def test_iniciar_en_la_web_no_cierra_la_del_celular(self):
        usuario = crear_cliente()
        token = self.iniciar(usuario)
        self.client.force_login(usuario, backend="django.contrib.auth.backends.ModelBackend")
        self.assertEqual(self.GET("auth/sesion/", token).status_code, 200)


class SesionTests(ApiTestCase):
    def test_datos_de_la_sesion(self):
        usuario, token = self.cliente_con_token()
        r = self.GET("auth/sesion/", token)
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual(datos["usuario"]["id"], usuario.pk)
        self.assertEqual(datos["cliente"]["id"], usuario.cliente.pk)
        self.assertIn("expira_en", datos)

    def test_cerrar_sesion(self):
        _, token = self.cliente_con_token()
        self.assertEqual(self.POST("auth/logout/", token=token).json(), {"ok": True})
        self.assertError(self.GET("auth/sesion/", token), 401, "no_autenticado")

    def test_cerrar_sesion_no_cierra_las_otras(self):
        usuario = crear_cliente()
        a, b = self.iniciar(usuario), self.iniciar(usuario)
        self.POST("auth/logout/", token=a)
        self.assertEqual(self.GET("auth/sesion/", b).status_code, 200)

    def test_un_token_vencido_no_sirve(self):
        _, token = self.cliente_con_token()
        TokenMovil.objects.update(expira_en=timezone.now() - timedelta(minutes=1))
        self.assertError(self.GET("auth/sesion/", token), 401, "no_autenticado")

    def test_si_la_cuenta_pasa_a_ser_del_equipo_deja_de_servir(self):
        usuario, token = self.cliente_con_token()
        usuario.groups.add(Group.objects.get(name=GRUPO_OPERADOR))
        self.assertError(self.GET("vehiculos/", token), 403, "rol_no_permitido")

    def test_si_la_cuenta_se_suspende_deja_de_servir(self):
        usuario, token = self.cliente_con_token()
        usuario.estado_id = ESTADO_SUSPENDIDO
        usuario.save()
        self.assertError(self.GET("vehiculos/", token), 403, "cuenta_no_habilitada")

    def test_refrescar_cambia_el_token(self):
        usuario, token = self.cliente_con_token()
        r = self.POST("auth/refrescar/", token=token)
        self.assertEqual(r.status_code, 200)
        nuevo = r.json()["token"]
        self.assertNotEqual(nuevo, token)
        self.assertError(self.GET("auth/sesion/", token), 401, "no_autenticado")
        self.assertEqual(self.GET("auth/sesion/", nuevo).status_code, 200)

    def test_refrescar_conserva_el_nombre_del_dispositivo(self):
        usuario = crear_cliente()
        token = self.iniciar(usuario, dispositivo="Galaxy S24")
        nuevo = self.POST("auth/refrescar/", token=token).json()["token"]
        self.assertEqual(TokenMovil.objects.get(huella__isnull=False, revocado_en__isnull=True).dispositivo, "Galaxy S24")
        self.assertEqual(self.GET("auth/sesion/", nuevo).status_code, 200)


class CambiarPasswordTests(ApiTestCase):
    def test_cambia_la_contrasena_y_cierra_las_otras_sesiones(self):
        usuario = crear_cliente()
        actual, otra = self.iniciar(usuario), self.iniciar(usuario)
        r = self.POST(
            "auth/cambiar-password/",
            {"password_actual": CLAVE, "password_nueva": "Otra-clave-segura-456"},
            token=actual,
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["sesiones_cerradas"], 1)
        self.assertEqual(self.GET("auth/sesion/", actual).status_code, 200)
        self.assertError(self.GET("auth/sesion/", otra), 401, "no_autenticado")
        self.assertError(self.POST("auth/login/", {"correo": usuario.correo, "password": CLAVE}), 401, "credenciales_invalidas")
        self.assertEqual(
            self.POST("auth/login/", {"correo": usuario.correo, "password": "Otra-clave-segura-456"}).status_code, 200
        )

    def test_la_contrasena_actual_debe_ser_correcta(self):
        _, token = self.cliente_con_token()
        r = self.POST(
            "auth/cambiar-password/", {"password_actual": "mala", "password_nueva": "Otra-clave-segura-456"}, token=token
        )
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("password_actual", error["campos"])

    def test_la_nueva_debe_cumplir_las_reglas(self):
        _, token = self.cliente_con_token()
        r = self.POST("auth/cambiar-password/", {"password_actual": CLAVE, "password_nueva": "12345678"}, token=token)
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("password_nueva", error["campos"])

    def test_se_frena_el_adivinar_la_contrasena_actual(self):
        _, token = self.cliente_con_token()
        for _ in range(5):
            self.POST("auth/cambiar-password/", {"password_actual": "mala", "password_nueva": "Otra-clave-segura-456"}, token=token)
        r = self.POST("auth/cambiar-password/", {"password_actual": CLAVE, "password_nueva": "Otra-clave-segura-456"}, token=token)
        self.assertError(r, 429, "demasiados_intentos")

    def test_una_cuenta_de_google_no_tiene_contrasena_que_cambiar(self):
        usuario, token = self.cliente_con_token()
        usuario.set_unusable_password()
        usuario.save(update_fields=["password"])
        r = self.POST("auth/cambiar-password/", {"password_actual": "x", "password_nueva": "Otra-clave-segura-456"}, token=token)
        self.assertError(r, 400, "regla_negocio")
