import json
import time

from django.core.cache import cache
from django.test import Client, TestCase

from apps.usuarios.tests.utiles import CLAVE, crear_cliente

BASE = "/api/movil/"


class ApiTestCase(TestCase):
    """Base de las pruebas de la API móvil: cliente JSON y atajos para iniciar sesión."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def llamar(self, metodo, ruta, datos=None, token=None, **extra):
        if token:
            extra["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        cliente = Client()
        url = BASE + ruta
        if metodo == "get":
            return getattr(cliente, "get")(url, datos or {}, **extra)
        return getattr(cliente, metodo)(
            url, data=json.dumps(datos if datos is not None else {}), content_type="application/json", **extra
        )

    def GET(self, ruta, token=None, datos=None, **extra):
        return self.llamar("get", ruta, datos, token, **extra)

    def POST(self, ruta, datos=None, token=None, **extra):
        return self.llamar("post", ruta, datos, token, **extra)

    def PUT(self, ruta, datos=None, token=None, **extra):
        return self.llamar("put", ruta, datos, token, **extra)

    def PATCH(self, ruta, datos=None, token=None, **extra):
        return self.llamar("patch", ruta, datos, token, **extra)

    def DELETE(self, ruta, token=None, **extra):
        return self.llamar("delete", ruta, None, token, **extra)

    def iniciar(self, usuario, password=CLAVE, **extra):
        """El token de una sesión móvil nueva de `usuario`."""
        respuesta = self.POST("auth/login/", {"correo": usuario.correo, "password": password, **extra})
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        return respuesta.json()["token"]

    def cliente_con_token(self, correo="cliente@example.com"):
        usuario = crear_cliente(correo)
        return usuario, self.iniciar(usuario)

    def assertError(self, respuesta, estado, codigo):
        self.assertEqual(respuesta.status_code, estado, respuesta.content)
        cuerpo = respuesta.json()
        self.assertEqual(set(cuerpo), {"error"})
        self.assertEqual(cuerpo["error"]["codigo"], codigo)
        self.assertTrue(cuerpo["error"]["mensaje"])
        self.assertIsInstance(cuerpo["error"]["campos"], dict)
        return cuerpo["error"]


def claims_google(correo="gael@example.com", sub="google-sub-1", nombres="Gael", apellidos="Ríos", **extra):
    ahora = int(time.time())
    datos = {
        "iss": "https://accounts.google.com",
        "sub": sub,
        "email": correo,
        "email_verified": True,
        "given_name": nombres,
        "family_name": apellidos,
        "iat": ahora,
        "exp": ahora + 3600,
    }
    datos.update(extra)
    return datos
