from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from apps.notificaciones.models import Notificacion
from apps.notificaciones.services import notificaciones as servicio
from apps.notificaciones.tests.utiles import aviso
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador


def entrar(usuario):
    c = Client()
    c.force_login(usuario, backend=BACKEND)
    return c


class AccesoTests(TestCase):
    def test_exige_sesion(self):
        for nombre, args in (
            ("lista", []), ("recientes", []), ("contador", []), ("abrir", [1]),
        ):
            with self.subTest(nombre=nombre):
                r = Client().get(reverse(f"notificaciones:{nombre}", args=args))
                self.assertEqual(r.status_code, 302)
                self.assertIn(reverse("account_login"), r["Location"])

    def test_las_acciones_exigen_sesion_y_post(self):
        c = Client()
        for nombre, args in (("marcar_todas", []), ("marcar_leida", [1]), ("eliminar", [1])):
            with self.subTest(nombre=nombre):
                self.assertEqual(c.post(reverse(f"notificaciones:{nombre}", args=args)).status_code, 302)
        usuario = crear_cliente()
        n = aviso(usuario, 1)
        dentro = entrar(usuario)
        self.assertEqual(dentro.get(reverse("notificaciones:eliminar", args=[n.pk])).status_code, 405)
        self.assertEqual(dentro.get(reverse("notificaciones:marcar_todas")).status_code, 405)
        self.assertTrue(Notificacion.objects.filter(pk=n.pk).exists())

    def test_el_personal_tambien_tiene_sus_avisos(self):
        for usuario in (crear_operador(), crear_administrador()):
            with self.subTest(usuario=usuario.correo):
                r = entrar(usuario).get(reverse("notificaciones:lista"))
                self.assertEqual(r.status_code, 200)
                self.assertNotContains(r, "Avisos por correo")


class ListaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = crear_cliente("a@example.com")
        self.otro = crear_cliente("b@example.com")
        self.c = entrar(self.usuario)

    def test_solo_muestra_las_propias(self):
        aviso(self.usuario, 1, titulo="Mi aviso")
        aviso(self.otro, 1, titulo="Aviso ajeno")
        r = self.c.get(reverse("notificaciones:lista"))
        self.assertContains(r, "Mi aviso")
        self.assertNotContains(r, "Aviso ajeno")
        self.assertContains(r, "Avisos por correo")

    def test_vacia(self):
        self.assertContains(self.c.get(reverse("notificaciones:lista")), "No hay notificaciones")

    def test_filtro_sin_leer(self):
        a = aviso(self.usuario, 1, titulo="Pendiente")
        b = aviso(self.usuario, 2, titulo="Leída")
        servicio.marcar_leida(self.usuario, b.pk)
        r = self.c.get(reverse("notificaciones:lista"), {"filtro": "sin_leer"})
        self.assertContains(r, "Pendiente")
        self.assertNotContains(r, ">Leída<")
        self.assertEqual(a.leida, False)

    def test_pagina(self):
        for i in range(1, 26):
            aviso(self.usuario, i)
        r = self.c.get(reverse("notificaciones:lista"))
        self.assertEqual(len(r.context["pagina"]), 20)
        self.assertEqual(len(self.c.get(reverse("notificaciones:lista"), {"pagina": 2}).context["pagina"]), 5)

    def test_la_campana_cuenta_las_pendientes(self):
        aviso(self.usuario, 1)
        aviso(self.usuario, 2)
        r = self.c.get(reverse("notificaciones:lista"))
        self.assertContains(r, 'id="campana-notificaciones"')
        self.assertContains(r, "Notificaciones: 2 sin leer")

    def test_sin_sesion_la_barra_no_tiene_campana(self):
        r = Client().get(reverse("guest:inicio"))
        self.assertNotContains(r, "campana-notificaciones")


class CampanaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = crear_cliente("a@example.com")
        self.c = entrar(self.usuario)

    def test_contador(self):
        aviso(self.usuario, 1)
        self.assertEqual(self.c.get(reverse("notificaciones:contador")).json(), {"no_leidas": 1})

    def test_fragmento_reciente(self):
        aviso(self.usuario, 1, titulo="Primero")
        r = self.c.get(reverse("notificaciones:recientes"))
        self.assertContains(r, "Primero")
        self.assertContains(r, "Marcar todas como leídas")
        self.assertContains(r, 'data-total-sin-leer="1"')
        self.assertNotContains(r, "<html")

    def test_fragmento_vacio(self):
        self.assertContains(self.c.get(reverse("notificaciones:recientes")), "no tienes notificaciones")


class AccionesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = crear_cliente("a@example.com")
        self.otro = crear_cliente("b@example.com")
        self.c = entrar(self.usuario)

    def test_abrir_marca_leida_y_lleva_al_enlace(self):
        n = aviso(self.usuario, 1, enlace="/cliente/ajustes/")
        r = self.c.get(reverse("notificaciones:abrir", args=[n.pk]))
        self.assertRedirects(r, "/cliente/ajustes/", fetch_redirect_response=False)
        self.assertTrue(Notificacion.objects.get(pk=n.pk).leida)

    def test_abrir_sin_enlace_vuelve_a_la_lista(self):
        n = aviso(self.usuario, 1, enlace="")
        r = self.c.get(reverse("notificaciones:abrir", args=[n.pk]))
        self.assertRedirects(r, reverse("notificaciones:lista"), fetch_redirect_response=False)

    def test_abrir_lo_ajeno_no_marca_nada(self):
        n = aviso(self.otro, 1)
        r = self.c.get(reverse("notificaciones:abrir", args=[n.pk]))
        self.assertRedirects(r, reverse("notificaciones:lista"), fetch_redirect_response=False)
        self.assertFalse(Notificacion.objects.get(pk=n.pk).leida)

    def test_un_enlace_externo_guardado_por_otra_via_no_se_sigue(self):
        n = aviso(self.usuario, 1)
        Notificacion.objects.filter(pk=n.pk).update(enlace="https://malo.example/robo")
        r = self.c.get(reverse("notificaciones:abrir", args=[n.pk]))
        self.assertRedirects(r, reverse("notificaciones:lista"), fetch_redirect_response=False)

    def test_marcar_leida_vuelve_a_donde_estaba(self):
        n = aviso(self.usuario, 1)
        r = self.c.post(reverse("notificaciones:marcar_leida", args=[n.pk]), {"siguiente": "/notificaciones/?filtro=sin_leer"})
        self.assertRedirects(r, "/notificaciones/?filtro=sin_leer", fetch_redirect_response=False)
        self.assertTrue(Notificacion.objects.get(pk=n.pk).leida)

    def test_siguiente_externo_se_ignora(self):
        n = aviso(self.usuario, 1)
        for malo in ("https://malo.example/", "//malo.example/", "javascript:alert(1)"):
            with self.subTest(malo=malo):
                r = self.c.post(reverse("notificaciones:marcar_leida", args=[n.pk]), {"siguiente": malo})
                self.assertRedirects(r, reverse("notificaciones:lista"), fetch_redirect_response=False)

    def test_marcar_todas(self):
        aviso(self.usuario, 1)
        aviso(self.usuario, 2)
        ajeno = aviso(self.otro, 1)
        self.c.post(reverse("notificaciones:marcar_todas"))
        self.assertEqual(Notificacion.objects.filter(usuario=self.usuario, leida_en__isnull=True).count(), 0)
        self.assertFalse(Notificacion.objects.get(pk=ajeno.pk).leida)

    def test_eliminar_solo_lo_propio(self):
        mia = aviso(self.usuario, 1)
        ajena = aviso(self.otro, 1)
        self.c.post(reverse("notificaciones:eliminar", args=[mia.pk]))
        self.c.post(reverse("notificaciones:eliminar", args=[ajena.pk]))
        self.assertFalse(Notificacion.objects.filter(pk=mia.pk).exists())
        self.assertTrue(Notificacion.objects.filter(pk=ajena.pk).exists())

    def test_las_acciones_exigen_csrf(self):
        n = aviso(self.usuario, 1)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.usuario, backend=BACKEND)
        self.assertEqual(c.post(reverse("notificaciones:eliminar", args=[n.pk])).status_code, 403)
        self.assertTrue(Notificacion.objects.filter(pk=n.pk).exists())


class PanelTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_abrir_el_panel_genera_los_avisos_de_recordatorios(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.control.models import Mantenimiento, Recordatorio
        from apps.control.tests.utiles import vehiculo_de_prueba

        usuario, vehiculo = vehiculo_de_prueba()
        Recordatorio.objects.create(vehiculo=vehiculo, tipo="aceite", cada_dias=30)
        Mantenimiento.objects.create(
            vehiculo=vehiculo, tipo="aceite", fecha=timezone.localdate() - timedelta(days=90), kilometraje=1
        )
        r = entrar(usuario).get(reverse("customer:panel"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Notificacion.objects.filter(usuario=usuario, tipo="recordatorio").count(), 1)

    def test_el_panel_sigue_funcionando_si_los_avisos_fallan(self):
        from unittest import mock

        usuario = crear_cliente()
        with mock.patch("apps.notificaciones.services.recordatorios.revisar_cliente", side_effect=RuntimeError("boom")):
            with self.assertLogs("apps.notificaciones.services.avisos", level="ERROR"):
                r = entrar(usuario).get(reverse("customer:panel"))
        self.assertEqual(r.status_code, 200)
