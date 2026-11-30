from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.core.models import ClaveRecurso, ConfiguracionPlataforma, RecursoGrafico
from apps.portal.guest.views import CONTACTO_MAX_ENVIOS
from apps.telemetria.models import TipoAlerta
from apps.usuarios.tests.utiles import BACKEND, crear_cliente

CONTACTO = "contacto@carpulse.test"


def configurar(**campos):
    cache.clear()
    configuracion = ConfiguracionPlataforma.objects.first() or ConfiguracionPlataforma()
    for campo, valor in campos.items():
        setattr(configuracion, campo, valor)
    configuracion.save()
    cache.clear()
    return configuracion


class PaginasGuestTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_las_cuatro_paginas_publicas(self):
        for nombre in ("guest:inicio", "guest:manual", "guest:contacto", "guest:terminos"):
            respuesta = self.client.get(reverse(nombre))
            self.assertEqual(respuesta.status_code, 200, nombre)
            self.assertContains(respuesta, "CarPulse")
            self.assertContains(respuesta, 'id="contenido-principal"')

    def test_menu_publico_con_las_tres_rutas(self):
        respuesta = self.client.get(reverse("guest:inicio"))
        for nombre in ("guest:inicio", "guest:manual", "guest:contacto"):
            self.assertContains(respuesta, f'href="{reverse(nombre)}"')
        self.assertContains(respuesta, reverse("account_login"))
        self.assertContains(respuesta, reverse("account_signup"))
        self.assertContains(respuesta, 'aria-current="page"', count=1)

    def test_pie_con_los_enlaces_publicos(self):
        respuesta = self.client.get(reverse("guest:manual"))
        self.assertContains(respuesta, reverse("guest:terminos"))
        self.assertContains(respuesta, "Términos y condiciones")

    def test_inicio_invita_a_crear_cuenta_si_no_hay_sesion(self):
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "necesitas la tarjeta")
        self.assertNotContains(respuesta, "Ir a mi panel")

    def test_inicio_con_sesion_lleva_al_panel(self):
        cliente = Client()
        cliente.force_login(crear_cliente(), backend=BACKEND)
        respuesta = cliente.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "Ir a mi panel")
        self.assertContains(respuesta, reverse("redirigir"))
        self.assertContains(respuesta, "Cerrar sesión")
        self.assertNotContains(respuesta, reverse("account_signup"))
        self.assertNotContains(respuesta, "necesitas la tarjeta")

    def test_inicio_muestra_el_limite_de_vehiculos_configurado(self):
        configurar(max_vehiculos_por_cliente=5)
        self.assertContains(self.client.get(reverse("guest:inicio")), "Hasta 5 vehículos")

    def test_inicio_con_imagen_principal(self):
        self.assertNotContains(self.client.get(reverse("guest:inicio")), "--hero-imagen")
        RecursoGrafico.objects.create(clave=ClaveRecurso.HERO_INICIO, ruta="recursos/hero.png")
        cache.clear()
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "--hero-imagen")
        self.assertContains(respuesta, "con-imagen")

    def test_logo_claro_y_oscuro(self):
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "icono-marca")
        self.assertNotContains(respuesta, "<img src=")
        RecursoGrafico.objects.create(clave=ClaveRecurso.LOGO, ruta="recursos/logo.png")
        cache.clear()
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "<img src=")
        self.assertNotContains(respuesta, "icono-marca")
        self.assertNotContains(respuesta, "logo-oscuro")
        RecursoGrafico.objects.create(clave=ClaveRecurso.LOGO_OSCURO, ruta="recursos/logo-oscuro.png")
        cache.clear()
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "logo-oscuro")
        self.assertContains(respuesta, "con-oscuro")

    def test_favicon(self):
        RecursoGrafico.objects.create(clave=ClaveRecurso.FAVICON, ruta="recursos/icono.png")
        cache.clear()
        self.assertContains(self.client.get(reverse("guest:inicio")), 'rel="icon"')


class ManualTests(TestCase):
    def test_tiene_todas_las_secciones(self):
        respuesta = self.client.get(reverse("guest:manual"))
        for seccion in ("primeros-pasos", "cuenta", "vehiculos", "alertas", "control", "ajustes", "preguntas"):
            self.assertContains(respuesta, f'id="{seccion}"')
            self.assertContains(respuesta, f'href="#{seccion}"')

    def test_explica_todos_los_tipos_de_alerta(self):
        respuesta = self.client.get(reverse("guest:manual"))
        for _, etiqueta in TipoAlerta.choices:
            self.assertContains(respuesta, etiqueta)

    def test_umbrales_de_combustible(self):
        respuesta = self.client.get(reverse("guest:manual"))
        self.assertContains(respuesta, "15 % o menos")
        self.assertContains(respuesta, "7 % o menos")

    def test_enlaces_del_manual(self):
        respuesta = self.client.get(reverse("guest:manual"))
        self.assertContains(respuesta, reverse("account_signup"))
        self.assertContains(respuesta, reverse("guest:contacto"))
        self.assertContains(respuesta, reverse("guest:terminos"))

    def test_preguntas_frecuentes(self):
        respuesta = self.client.get(reverse("guest:manual"))
        self.assertContains(respuesta, 'class="accordion-item"', count=5)

    def test_limite_de_vehiculos(self):
        configurar(max_vehiculos_por_cliente=2)
        self.assertContains(self.client.get(reverse("guest:manual")), "hasta 2 vehículos")


class ContactoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("guest:contacto")
        self.datos = {
            "nombre": "Luis Mora",
            "correo": "luis@example.com",
            "asunto": "soporte",
            "mensaje": "Mi tarjeta no se sincroniza desde ayer.",
            "otro_contacto": "",
        }

    def test_muestra_datos_y_formulario(self):
        configurar(correo_contacto=CONTACTO, telefono_contacto="+593 99 123 4567", sitio_web="https://carpulse.test")
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "mailto:" + CONTACTO)
        self.assertContains(respuesta, "tel:+593 99 123 4567")
        self.assertContains(respuesta, "https://carpulse.test")
        self.assertContains(respuesta, "Enviar mensaje")
        self.assertContains(respuesta, "Nosotros")

    def test_sin_correo_configurado_no_hay_formulario(self):
        configurar(correo_contacto=None)
        respuesta = self.client.get(self.url)
        self.assertNotContains(respuesta, "Enviar mensaje")
        self.assertContains(respuesta, "no está disponible")

    def test_envia_el_mensaje_por_correo(self):
        configurar(correo_contacto=CONTACTO)
        respuesta = self.client.post(self.url, self.datos)
        self.assertRedirects(respuesta, self.url, fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        enviado = mail.outbox[0]
        self.assertEqual(enviado.to, [CONTACTO])
        self.assertEqual(enviado.reply_to, ["luis@example.com"])
        self.assertEqual(enviado.subject, "[Contacto] Soporte técnico")
        self.assertIn("Luis Mora", enviado.body)
        self.assertIn("Mi tarjeta no se sincroniza desde ayer.", enviado.body)

    def test_avisa_que_se_envio(self):
        configurar(correo_contacto=CONTACTO)
        respuesta = self.client.post(self.url, self.datos, follow=True)
        self.assertContains(respuesta, "Recibimos tu mensaje")
        self.assertContains(respuesta, "toast-success")

    def test_datos_invalidos_no_envian_nada(self):
        configurar(correo_contacto=CONTACTO)
        for cambio in ({"correo": "no-es-un-correo"}, {"mensaje": "corto"}, {"nombre": ""}, {"asunto": "inventado"}):
            respuesta = self.client.post(self.url, {**self.datos, **cambio})
            self.assertEqual(respuesta.status_code, 400, cambio)
            self.assertContains(respuesta, "Enviar mensaje", status_code=400)
        self.assertEqual(len(mail.outbox), 0)

    def test_el_campo_trampa_no_envia_pero_aparenta_exito(self):
        configurar(correo_contacto=CONTACTO)
        respuesta = self.client.post(self.url, {**self.datos, "otro_contacto": "http://spam.example"})
        self.assertRedirects(respuesta, self.url, fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_de_mensajes_por_direccion(self):
        configurar(correo_contacto=CONTACTO)
        for _ in range(CONTACTO_MAX_ENVIOS):
            self.client.post(self.url, self.datos)
        self.assertEqual(len(mail.outbox), CONTACTO_MAX_ENVIOS)
        respuesta = self.client.post(self.url, self.datos, follow=True)
        self.assertEqual(len(mail.outbox), CONTACTO_MAX_ENVIOS)
        self.assertContains(respuesta, "varios mensajes seguidos")

    def test_sin_correo_configurado_el_envio_se_rechaza(self):
        configurar(correo_contacto=None)
        respuesta = self.client.post(self.url, self.datos)
        self.assertRedirects(respuesta, self.url, fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_si_falla_el_servidor_de_correo(self):
        configurar(correo_contacto=CONTACTO)
        with mock.patch.object(EmailMessage, "send", side_effect=OSError("sin conexión")):
            with self.assertLogs("apps.portal.guest.views", level="ERROR"):
                respuesta = self.client.post(self.url, self.datos)
        self.assertEqual(respuesta.status_code, 503)
        self.assertContains(respuesta, "No pudimos enviar tu mensaje", status_code=503)
        self.assertContains(respuesta, "Luis Mora", status_code=503)

    def test_un_nombre_con_saltos_de_linea_no_inyecta_cabeceras(self):
        configurar(correo_contacto=CONTACTO)
        self.client.post(self.url, {**self.datos, "nombre": "Ana\nBcc: otro@example.com"})
        enviado = mail.outbox[0]
        self.assertEqual(enviado.bcc, [])
        self.assertNotIn("Bcc", enviado.extra_headers)

    def test_el_campo_trampa_va_oculto_y_una_sola_vez(self):
        configurar(correo_contacto=CONTACTO)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, 'name="otro_contacto"', count=1)
        self.assertContains(respuesta, "trampa-contacto", count=1)
        for campo in ("nombre", "correo", "asunto", "mensaje"):
            self.assertContains(respuesta, f'name="{campo}"', count=1)

    def test_solo_acepta_get_y_post(self):
        self.assertEqual(self.client.put(self.url).status_code, 405)


class TerminosTests(TestCase):
    def test_pagina_provisional(self):
        respuesta = self.client.get(reverse("guest:terminos"))
        self.assertContains(respuesta, "Términos y condiciones")
        self.assertContains(respuesta, "El texto definitivo se publicará")


@override_settings(FUENTES_LOCALES=False)
class FuentesTests(TestCase):
    def test_por_defecto_usa_google_fonts(self):
        respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "fonts.googleapis.com/css2?family=Exo+2")
        self.assertContains(respuesta, "Material+Symbols+Rounded")
        self.assertNotContains(respuesta, "fuentes-locales.css")

    def test_con_fuentes_locales(self):
        with override_settings(FUENTES_LOCALES=True):
            respuesta = self.client.get(reverse("guest:inicio"))
        self.assertContains(respuesta, "css/fuentes-locales.css")
        self.assertNotContains(respuesta, "fonts.googleapis.com")
