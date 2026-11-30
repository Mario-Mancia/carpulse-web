from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django import forms
from django.template import engines
from django.test import Client, RequestFactory, SimpleTestCase, TestCase
from django.urls import resolve, reverse

from apps.dispositivos.tests.utiles import crear_tarjetas
from apps.portal.templatetags import ui
from apps.usuarios.forms.registro import RegistroSocialForm
from apps.usuarios.models import Usuario
from apps.usuarios.tests.utiles import BACKEND, CLAVE, crear_cliente, crear_operador


def pintar(plantilla, **contexto):
    return engines["django"].from_string(plantilla).render(contexto)


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class PantallaLoginTests(TestCase):
    def test_muestra_los_campos_con_el_diseno_nuevo(self):
        respuesta = self.client.get(reverse("account_login"))
        self.assertEqual(respuesta.status_code, 200)
        for texto in ('name="login"', 'name="password"', "form-control", "auth-icono", "acceso-lateral", "Ingresar"):
            self.assertContains(respuesta, texto)

    def test_enlaces_a_recuperar_y_a_crear_cuenta(self):
        respuesta = self.client.get(reverse("account_login"))
        self.assertContains(respuesta, "¿Olvidaste tu contraseña?")
        self.assertContains(respuesta, f'href="{reverse("account_reset_password")}"')
        self.assertContains(respuesta, f'href="{reverse("account_signup")}"')

    def test_la_clave_se_puede_mostrar_u_ocultar(self):
        self.assertContains(self.client.get(reverse("account_login")), "data-ver-clave")

    def test_clave_incorrecta_se_avisa_en_una_alerta(self):
        crear_cliente()
        respuesta = self.client.post(reverse("account_login"), {"login": "cliente@example.com", "password": "incorrecta"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "alert alert-danger")


class PantallaRegistroTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]
        self.url = reverse("account_signup")

    def datos(self, **cambios):
        datos = {
            "email": "nuevo@example.com", "password1": CLAVE, "password2": CLAVE, "nombres": "Nora",
            "apellidos": "Díaz", "telefono": "", "serial": self.serial, "codigo": self.codigo,
        }
        datos.update(cambios)
        return datos

    def test_agrupa_los_datos_la_clave_y_la_tarjeta(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        for texto in ("auth-ancho", "Tus datos", "Tu contraseña", "Tu tarjeta", "campo-mitad", "Crear cuenta"):
            self.assertContains(respuesta, texto)

    def test_muestra_la_ayuda_de_la_tarjeta(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Viene impreso en la tarjeta")
        self.assertContains(respuesta, "Es de un solo uso")

    def test_el_telefono_dice_opcional_una_sola_vez(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Teléfono (opcional)")
        self.assertNotContains(respuesta, "Teléfono (opcional) <span")

    def test_enlace_para_iniciar_sesion(self):
        self.assertContains(self.client.get(self.url), f'href="{reverse("account_login")}"')

    def test_clave_distinta_marca_el_campo_y_conserva_lo_escrito(self):
        respuesta = self.client.post(self.url, self.datos(password2="Otra-clave-9999"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "is-invalid")
        self.assertContains(respuesta, 'value="Nora"')
        self.assertFalse(Usuario.objects.filter(correo="nuevo@example.com").exists())

    def test_codigo_incorrecto_sale_en_una_alerta(self):
        respuesta = self.client.post(self.url, self.datos(codigo="AAAA-AAAA-AAAA"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "alert alert-danger")
        self.assertContains(respuesta, "no es válida")


class PantallasDeCuentaTests(TestCase):
    def test_recuperar_clave_pide_el_correo(self):
        respuesta = self.client.get(reverse("account_reset_password"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'name="email"')
        self.assertContains(respuesta, "form-control")
        self.assertContains(respuesta, "lock_reset")

    def test_recuperar_clave_termina_en_la_pantalla_de_aviso(self):
        respuesta = self.client.post(reverse("account_reset_password"), {"email": "nadie@example.com"})
        self.assertRedirects(respuesta, reverse("account_reset_password_done"), fetch_redirect_response=False)
        aviso = self.client.get(reverse("account_reset_password_done"))
        self.assertEqual(aviso.status_code, 200)
        self.assertContains(aviso, "mark_email_read")

    def test_correo_enviado_tiene_su_icono(self):
        respuesta = self.client.get(reverse("account_email_verification_sent"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "mark_email_unread")

    def test_salir_conserva_el_menu_y_no_muestra_el_panel_lateral(self):
        respuesta = entrar(crear_cliente()).get(reverse("account_logout"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'method="post"')
        self.assertContains(respuesta, "btn btn-primary")
        self.assertContains(respuesta, "Carla Pérez")
        self.assertNotContains(respuesta, "acceso-lateral")

    def test_cambiar_clave_usa_los_controles_nuevos(self):
        respuesta = entrar(crear_operador()).get(reverse("account_change_password"))
        self.assertContains(respuesta, 'name="oldpassword"')
        self.assertContains(respuesta, "form-control")
        self.assertGreaterEqual(respuesta.content.decode().count("data-ver-clave"), 2)
        self.assertNotContains(respuesta, "acceso-lateral")

    def test_correos_de_la_cuenta_muestran_estado_y_acciones(self):
        usuario = crear_cliente()
        EmailAddress.objects.update_or_create(
            user=usuario, email=usuario.correo, defaults={"primary": True, "verified": True}
        )
        respuesta = entrar(usuario).get(reverse("account_email"))
        self.assertEqual(respuesta.status_code, 200)
        for texto in ("text-bg-success", 'name="action_primary"', "btn-outline-danger", "form-check-input"):
            self.assertContains(respuesta, texto)


class ElementosDeAllauthTests(SimpleTestCase):
    def test_boton_destacado(self):
        html = pintar('{% load allauth %}{% element button type="submit" tags="prominent,login" %}Entrar{% endelement %}')
        for texto in ("btn btn-primary btn-lg", 'type="submit"', ">login<", "Entrar"):
            self.assertIn(texto, html)

    def test_boton_enlace_secundario(self):
        html = pintar('{% load allauth %}{% element button href="/x/" tags="secondary" %}Ir{% endelement %}')
        self.assertIn('<a href="/x/"', html)
        self.assertIn("btn-outline-secondary", html)
        self.assertNotIn("<button", html)

    def test_boton_de_borrar(self):
        html = pintar('{% load allauth %}{% element button type="submit" name="action_remove" tags="danger,delete" %}Quitar{% endelement %}')
        self.assertIn("btn-outline-danger", html)
        self.assertIn(">delete<", html)
        self.assertIn('name="action_remove"', html)

    def test_insignia(self):
        html = pintar('{% load allauth %}{% element badge tags="success,email" %}Verificada{% endelement %}')
        self.assertIn("text-bg-success", html)
        self.assertIn("Verificada", html)

    def test_alerta(self):
        html = pintar('{% load allauth %}{% element alert tags="error" %}{% slot message %}Falló{% endslot %}{% endelement %}')
        self.assertIn("alert-danger", html)
        self.assertIn("Falló", html)

    def test_encabezado_y_parrafo(self):
        html = pintar('{% load allauth %}{% element h1 %}Hola{% endelement %}{% element p %}Texto{% endelement %}')
        self.assertIn('class="auth-titulo"', html)
        self.assertIn('class="auth-texto"', html)

    def test_boton_de_google(self):
        html = pintar('{% load allauth %}{% element provider name="Google" provider_id="google" href="/cuenta/google/" %}{% endelement %}')
        self.assertIn("Continuar con Google", html)
        self.assertIn('href="/cuenta/google/"', html)
        self.assertIn('data-proveedor="google"', html)
        self.assertIn("<svg", html)

    def test_otro_proveedor_usa_un_icono_generico(self):
        html = pintar('{% load allauth %}{% element provider name="Otro" provider_id="otro" href="/x/" %}{% endelement %}')
        self.assertIn("Continuar con Otro", html)
        self.assertNotIn("<svg", html)
        self.assertIn(">login<", html)


class Formulario(forms.Form):
    nombres = forms.CharField()
    clave = forms.CharField(widget=forms.PasswordInput)
    acepto = forms.BooleanField(required=False)
    pais = forms.ChoiceField(choices=[("sv", "El Salvador")])
    serial = forms.CharField(required=False)
    propio = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "mio"}))


class FormularioSinTarjeta(forms.Form):
    nombres = forms.CharField()


class FiltrosDeAccesoTests(SimpleTestCase):
    def test_bs_elige_la_clase_por_tipo_de_control(self):
        f = Formulario()
        self.assertIn("form-control", ui.bs(f["nombres"]))
        self.assertIn("form-control", ui.bs(f["clave"]))
        self.assertIn("form-check-input", ui.bs(f["acepto"]))
        self.assertIn("form-select", ui.bs(f["pais"]))

    def test_bs_marca_los_errores(self):
        f = Formulario(data={})
        html = ui.bs(f["nombres"])
        self.assertIn("is-invalid", html)
        self.assertIn('aria-invalid="true"', html)
        self.assertNotIn("is-invalid", ui.bs(Formulario()["nombres"]))

    def test_bs_conserva_las_clases_propias_del_control(self):
        html = ui.bs(Formulario()["propio"])
        self.assertIn("mio", html)
        self.assertIn("form-control", html)

    def test_es_clave_y_es_casilla(self):
        f = Formulario()
        self.assertTrue(ui.es_clave(f["clave"]))
        self.assertFalse(ui.es_clave(f["nombres"]))
        self.assertTrue(ui.es_casilla(f["acepto"]))
        self.assertFalse(ui.es_casilla(f["pais"]))

    def test_clase_campo(self):
        f = Formulario()
        self.assertEqual(ui.clase_campo(f["nombres"]), "campo-mitad")
        self.assertEqual(ui.clase_campo(f["serial"]), "campo-mitad")
        self.assertEqual(ui.clase_campo(f["clave"]), "")

    def test_grupo_campo_solo_aparece_en_formularios_con_tarjeta(self):
        self.assertEqual(ui.grupo_campo(Formulario()["nombres"]), ("Tus datos", "badge"))
        self.assertEqual(ui.grupo_campo(Formulario()["serial"]), ("Tu tarjeta", "credit_card"))
        self.assertIsNone(ui.grupo_campo(Formulario()["pais"]))
        self.assertIsNone(ui.grupo_campo(FormularioSinTarjeta()["nombres"]))

    def test_icono_segun_la_ruta(self):
        peticion = RequestFactory().get(reverse("account_login"))
        peticion.resolver_match = resolve(reverse("account_login"))
        self.assertEqual(ui.icono_acceso({"request": peticion}), "login")
        self.assertEqual(ui.icono_acceso({}), "shield_person")

    def test_los_iconos_apuntan_a_rutas_reales(self):
        con_argumentos = ("account_reset_password_from_key", "account_confirm_email")
        for nombre in ui.ICONOS_ACCESO:
            if nombre not in con_argumentos:
                reverse(nombre)


class CamposDelRegistroSocialTests(TestCase):
    def setUp(self):
        _, tarjetas = crear_tarjetas(1)
        self.serial, self.codigo = tarjetas[0]

    def sociallogin(self):
        usuario = Usuario(correo="google@example.com", nombres="", apellidos="")
        cuenta = SocialAccount(
            provider="google", uid="1234567890",
            extra_data={"given_name": "Gina", "family_name": "Soto", "email": "google@example.com"},
        )
        direccion = EmailAddress(email="google@example.com", verified=True, primary=True)
        return SocialLogin(user=usuario, account=cuenta, email_addresses=[direccion])

    def test_agrupa_los_campos_y_muestra_la_ayuda(self):
        formulario = RegistroSocialForm(sociallogin=self.sociallogin())
        html = pintar("{% load allauth %}{% element fields form=form %}{% endelement %}", form=formulario)
        for texto in ("Tus datos", "Tu tarjeta", "campo-mitad", 'name="serial"', "Viene impreso en la tarjeta"):
            self.assertIn(texto, html)
        self.assertNotIn("Tu contraseña", html)

    def test_el_error_de_la_tarjeta_sale_en_una_alerta(self):
        datos = {
            "email": "google@example.com", "nombres": "Gina", "apellidos": "Soto", "telefono": "",
            "serial": self.serial, "codigo": "AAAA-AAAA-AAAA",
        }
        formulario = RegistroSocialForm(datos, sociallogin=self.sociallogin())
        self.assertFalse(formulario.is_valid())
        html = pintar("{% load allauth %}{% element fields form=form %}{% endelement %}", form=formulario)
        self.assertIn("alert alert-danger", html)
        self.assertIn("no es válida", html)
