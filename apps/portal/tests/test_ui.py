from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages import constants as niveles
from django.contrib.messages.storage.fallback import FallbackStorage
from django.template.loader import render_to_string
from django.test import Client, RequestFactory, TestCase
from django.urls import resolve, reverse

from apps.portal.templatetags import ui
from apps.usuarios.tests.utiles import (
    BACKEND,
    crear_administrador,
    crear_cliente,
    crear_operador,
    crear_superusuario,
)

ESTATICOS = Path(settings.BASE_DIR) / "static"


def contexto(ruta=None, usuario=None):
    """Contexto de plantilla mínimo con request, resolución de ruta y usuario."""
    request = RequestFactory().get(ruta or "/")
    if ruta:
        request.resolver_match = resolve(ruta)
    request.user = usuario if usuario is not None else AnonymousUser()
    return {"request": request, "user": request.user}


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class PanelActualTests(TestCase):
    def test_por_modulo(self):
        self.assertEqual(ui.panel_actual(contexto(reverse("customer:panel"))), "customer")
        self.assertEqual(ui.panel_actual(contexto(reverse("customer:ajustes"))), "customer")
        self.assertEqual(ui.panel_actual(contexto(reverse("gestion:panel"))), "gestion")
        self.assertEqual(ui.panel_actual(contexto(reverse("gestion:clientes"))), "gestion")

    def test_paginas_publicas_siempre_usan_el_menu_publico(self):
        cliente = crear_cliente()
        self.assertEqual(ui.panel_actual(contexto(reverse("guest:inicio"), cliente)), "guest")
        self.assertEqual(ui.panel_actual(contexto(reverse("guest:manual"), crear_operador())), "guest")

    def test_cuenta_de_allauth_usa_el_menu_del_rol(self):
        ruta = reverse("account_change_password")
        self.assertEqual(ui.panel_actual(contexto(ruta, crear_cliente())), "customer")
        self.assertEqual(ui.panel_actual(contexto(ruta, crear_operador())), "gestion")
        self.assertEqual(ui.panel_actual(contexto(ruta, crear_administrador("a2@example.com", "EMP-901"))), "gestion")
        self.assertEqual(ui.panel_actual(contexto(reverse("account_login"))), "guest")

    def test_con_sesion_siempre_el_modulo_propio(self):
        cliente, operador = crear_cliente(), crear_operador()
        self.assertEqual(ui.panel_actual(contexto(reverse("customer:ajustes"), operador)), "gestion")
        self.assertEqual(ui.panel_actual(contexto(reverse("gestion:panel"), cliente)), "customer")
        self.assertEqual(ui.panel_actual(contexto(reverse("gestion:panel"), operador)), "gestion")

    def test_sin_request_o_sin_ruta(self):
        self.assertEqual(ui.panel_actual({}), "guest")
        self.assertEqual(ui.panel_actual(contexto()), "guest")


class ActivoTests(TestCase):
    def test_coincidencia_exacta_y_con_comodin(self):
        ctx = contexto(reverse("customer:vehiculo_alertas", args=[1]))
        self.assertEqual(ui.activo(ctx, "customer:vehiculo_*"), "active")
        self.assertEqual(ui.activo(ctx, "customer:panel", "customer:vehiculo_alertas"), "active")
        self.assertEqual(ui.activo(ctx, "customer:panel"), "")
        self.assertEqual(ui.activo(ctx, "gestion:*"), "")

    def test_rutas_sin_espacio_de_nombres(self):
        ctx = contexto(reverse("account_login"))
        self.assertEqual(ui.activo(ctx, "account_login"), "active")
        self.assertEqual(ui.activo(ctx, "customer:*"), "")

    def test_sin_ruta_resuelta(self):
        self.assertEqual(ui.activo(contexto(), "guest:inicio"), "")
        self.assertEqual(ui.activo({}, "guest:inicio"), "")


class EsRolTests(TestCase):
    def test_roles(self):
        cliente, operador = crear_cliente(), crear_operador()
        administrador = crear_administrador("a2@example.com", "EMP-901")
        self.assertTrue(ui.es_rol(contexto(usuario=cliente), "Customer"))
        self.assertFalse(ui.es_rol(contexto(usuario=cliente), "Administrator"))
        self.assertTrue(ui.es_rol(contexto(usuario=operador), "Operator", "Administrator"))
        self.assertFalse(ui.es_rol(contexto(usuario=operador), "Administrator"))
        self.assertTrue(ui.es_rol(contexto(usuario=administrador), "Administrator"))
        self.assertTrue(ui.es_rol(contexto(usuario=crear_superusuario()), "Administrator"))

    def test_anonimo(self):
        self.assertFalse(ui.es_rol(contexto(), "Customer"))
        self.assertFalse(ui.es_rol({}, "Customer"))


class FiltrosTests(TestCase):
    def test_avisos(self):
        for nivel, tipo, icono, titulo in (
            ("success", "success", "check_circle", "Listo"),
            ("error", "error", "error", "Error"),
            ("warning", "warning", "warning", "Atención"),
            ("info", "info", "info", "Información"),
            ("debug", "info", "info", "Información"),
            ("raro", "info", "info", "Información"),
        ):
            self.assertEqual(ui.tipo_toast(nivel), tipo, nivel)
            self.assertEqual(ui.icono_toast(nivel), icono, nivel)
            self.assertEqual(ui.titulo_toast(nivel), titulo, nivel)

    def test_inicial(self):
        self.assertEqual(ui.inicial("carla"), "C")
        self.assertEqual(ui.inicial("  ñandú"), "Ñ")
        self.assertEqual(ui.inicial(""), "")
        self.assertEqual(ui.inicial(None), "")
        self.assertEqual(niveles.ERROR, 40)  # los niveles estándar de Django siguen siendo los esperados


class BarraPorRolTests(TestCase):
    def test_cliente(self):
        respuesta = entrar(crear_cliente()).get(reverse("customer:panel"))
        for nombre in ("customer:panel", "customer:agregar_dispositivo", "customer:ajustes", "guest:manual"):
            self.assertContains(respuesta, f'href="{reverse(nombre)}"')
        self.assertContains(respuesta, 'aria-current="page"')
        self.assertContains(respuesta, "Mis vehículos")
        self.assertNotContains(respuesta, reverse("gestion:panel"))
        self.assertNotContains(respuesta, reverse("account_signup"))

    def test_marca_la_pagina_actual(self):
        respuesta = entrar(crear_cliente()).get(reverse("customer:ajustes"))
        self.assertContains(respuesta, 'class="nav-link active"', count=1)
        self.assertContains(respuesta, "Ajustes")

    def test_operador_no_ve_la_administracion(self):
        respuesta = entrar(crear_operador()).get(reverse("gestion:panel"))
        for nombre in ("gestion:panel", "gestion:dispositivos", "gestion:clientes"):
            self.assertContains(respuesta, f'href="{reverse(nombre)}"')
        for nombre in ("gestion:empleados", "gestion:lotes", "gestion:auditoria", "gestion:configuracion"):
            self.assertNotContains(respuesta, f'href="{reverse(nombre)}"')
        self.assertNotContains(respuesta, "Administración")
        self.assertNotContains(respuesta, reverse("customer:panel"))

    def test_administrador_ve_el_menu_de_administracion(self):
        respuesta = entrar(crear_administrador()).get(reverse("gestion:panel"))
        self.assertContains(respuesta, "Administración")
        for nombre in ("gestion:empleados", "gestion:lotes", "gestion:auditoria", "gestion:configuracion"):
            self.assertContains(respuesta, f'href="{reverse(nombre)}"')

    def test_superusuario_ve_el_menu_de_administracion(self):
        respuesta = entrar(crear_superusuario()).get(reverse("gestion:panel"))
        self.assertContains(respuesta, "Administración")

    def test_menu_activo_en_gestion(self):
        respuesta = entrar(crear_administrador()).get(reverse("gestion:empleados"))
        self.assertContains(respuesta, "dropdown-toggle active")

    def test_menu_de_la_cuenta(self):
        respuesta = entrar(crear_cliente()).get(reverse("customer:panel"))
        self.assertContains(respuesta, reverse("account_change_password"))
        self.assertContains(respuesta, reverse("account_logout"))
        self.assertContains(respuesta, "Carla Pérez")

    def test_cuenta_de_allauth_conserva_el_menu_del_rol(self):
        respuesta = entrar(crear_operador()).get(reverse("account_change_password"))
        self.assertContains(respuesta, f'href="{reverse("gestion:dispositivos")}"')

    def test_boton_de_tema_en_todas_las_paginas(self):
        for url in (reverse("guest:inicio"), reverse("account_login"), reverse("account_signup")):
            self.assertContains(self.client.get(url), "data-alternar-tema")
        self.assertContains(entrar(crear_cliente()).get(reverse("customer:panel")), "data-alternar-tema")


class DisenoBaseTests(TestCase):
    def test_tema_se_define_antes_de_pintar(self):
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, 'data-bs-theme="light"')
        self.assertContains(respuesta, 'localStorage.getItem("tema")')
        self.assertContains(respuesta, "prefers-color-scheme: dark")

    def test_carga_estilos_y_scripts(self):
        respuesta = self.client.get(reverse("guest:inicio"))
        for ruta in ("css/app.css", "css/componentes.css", "js/tema.js", "js/toasts.js", "js/ui.js"):
            self.assertContains(respuesta, ruta)
        self.assertContains(respuesta, "bootstrap@5.3.3")

    def test_enlace_para_saltar_al_contenido(self):
        self.assertContains(self.client.get(reverse("guest:inicio")), 'href="#contenido-principal"')

    def test_el_panel_hereda_el_mismo_diseno(self):
        respuesta = entrar(crear_cliente()).get(reverse("customer:panel"))
        self.assertContains(respuesta, 'id="contenido-principal"')
        self.assertContains(respuesta, "pie-pagina")
        self.assertContains(respuesta, "css/componentes.css")

    def test_error_404(self):
        respuesta = self.client.get("/esta-ruta-no-existe/")
        self.assertEqual(respuesta.status_code, 404)
        self.assertContains(respuesta, "Página no encontrada", status_code=404)
        self.assertContains(respuesta, "Volver al inicio", status_code=404)

    def test_error_403(self):
        respuesta = entrar(crear_operador()).get(reverse("customer:ajustes"))
        self.assertEqual(respuesta.status_code, 403)
        self.assertContains(respuesta, "No tiene permiso para ver esta página.", status_code=403)
        self.assertContains(respuesta, f'href="{reverse("gestion:dispositivos")}"', status_code=403)
        self.assertNotContains(respuesta, f'href="{reverse("customer:agregar_dispositivo")}"', status_code=403)

    def test_error_500_no_depende_de_nada(self):
        html = render_to_string("500.html")
        self.assertIn("500", html)
        self.assertIn("Volver al inicio", html)
        self.assertNotIn("{%", html)


class ComponentesTests(TestCase):
    def test_encabezado(self):
        html = render_to_string("components/encabezado.html", {"titulo": "Clientes", "subtitulo": "Lista", "icono": "groups"})
        self.assertIn("Clientes", html)
        self.assertIn("Lista", html)
        self.assertIn("groups", html)

    def test_encabezado_sin_icono_ni_subtitulo(self):
        html = render_to_string("components/encabezado.html", {"titulo": "Solo título"})
        self.assertIn("Solo título", html)
        self.assertNotIn("icono-encabezado", html)

    def test_estado_vacio(self):
        html = render_to_string("components/estado_vacio.html", {"mensaje": "Nada por aquí", "icono": "inbox"})
        self.assertIn("Nada por aquí", html)
        self.assertIn("estado-vacio", html)

    def test_mensajes_se_escapan(self):
        request = RequestFactory().get("/")
        request.session = {}
        request._messages = FallbackStorage(request)
        messages.error(request, "<script>alert(1)</script>")
        html = render_to_string("components/mensajes.html", {"messages": messages.get_messages(request)})
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("toast-error", html)
        self.assertIn(">error</span>", html)


class ArchivosEstaticosTests(TestCase):
    def test_existen(self):
        for ruta in (
            "css/app.css",
            "css/componentes.css",
            "css/fuentes-locales.css",
            "js/tema.js",
            "js/toasts.js",
            "js/ui.js",
            "fonts/LEEME.txt",
        ):
            self.assertTrue((ESTATICOS / ruta).is_file(), ruta)

    def test_paleta_y_tipografia(self):
        css = (ESTATICOS / "css/app.css").read_text(encoding="utf-8")
        self.assertIn('[data-bs-theme="dark"]', css)
        for color in ("#0F4C81", "#6FA8E8", "#08131F", "#F4F8FC"):
            self.assertIn(color, css)
        self.assertIn('"Exo 2"', css)
        self.assertNotIn("Roboto", css)

    def test_la_barra_usa_los_nombres_de_clases_del_css(self):
        css = (ESTATICOS / "css/app.css").read_text(encoding="utf-8") + (ESTATICOS / "css/componentes.css").read_text(encoding="utf-8")
        for clase in (".barra-superior", ".toast-md", ".pie-pagina", ".btn-tonal", ".heroe-cp", ".indice-manual", ".logo-oscuro"):
            self.assertIn(clase, css)

    def test_el_tema_usa_la_misma_clave_en_el_script_y_en_la_plantilla(self):
        js = (ESTATICOS / "js/tema.js").read_text(encoding="utf-8")
        self.assertIn('var CLAVE = "tema";', js)
        self.assertContains(self.client.get(reverse("guest:inicio")), 'localStorage.getItem("tema")')
