from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.notificaciones.models import Notificacion
from apps.notificaciones.selectors import notificaciones as selector
from apps.notificaciones.services import notificaciones as servicio
from apps.notificaciones.tests.utiles import aviso
from apps.usuarios.tests.utiles import crear_cliente


class CrearTests(TestCase):
    def setUp(self):
        self.usuario = crear_cliente("a@example.com")

    def test_crea_un_aviso(self):
        nueva = aviso(self.usuario, 1)
        self.assertIsNotNone(nueva)
        self.assertFalse(nueva.leida)
        self.assertEqual(nueva.icono, "campaign")
        self.assertEqual(str(nueva), "Aviso 1")

    def test_la_misma_clave_no_se_duplica(self):
        self.assertIsNotNone(aviso(self.usuario, 1))
        self.assertIsNone(aviso(self.usuario, 1))
        self.assertEqual(Notificacion.objects.count(), 1)

    def test_la_clave_es_por_persona(self):
        otro = crear_cliente("b@example.com")
        self.assertIsNotNone(aviso(self.usuario, 1))
        self.assertIsNotNone(aviso(otro, 1))

    def test_recorta_textos_largos(self):
        nueva = aviso(self.usuario, 1, titulo="T" * 300, mensaje="M" * 500)
        self.assertEqual((len(nueva.titulo), len(nueva.mensaje)), (120, 300))

    def test_solo_acepta_rutas_internas(self):
        for enlace in ("https://malo.example/x", "//malo.example/x", "javascript:alert(1)"):
            with self.subTest(enlace=enlace), self.assertRaises(ValidationError):
                aviso(self.usuario, 1, enlace=enlace)
        self.assertIsNotNone(aviso(self.usuario, 2, enlace=""))
        self.assertIsNotNone(aviso(self.usuario, 3, enlace="/cliente/vehiculos/1/?x=1"))

    def test_la_base_rechaza_claves_repetidas_y_tipos_raros(self):
        aviso(self.usuario, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Notificacion.objects.bulk_create(
                [Notificacion(usuario=self.usuario, tipo="sistema", nivel="info", titulo="x", clave="prueba:1")]
            )


class LecturaTests(TestCase):
    def setUp(self):
        self.usuario = crear_cliente("a@example.com")
        self.otro = crear_cliente("b@example.com")

    def test_marcar_leida_es_idempotente(self):
        n = aviso(self.usuario, 1)
        self.assertTrue(servicio.marcar_leida(self.usuario, n.pk))
        primera = Notificacion.objects.get(pk=n.pk).leida_en
        self.assertIsNotNone(primera)
        self.assertTrue(servicio.marcar_leida(self.usuario, n.pk))
        self.assertEqual(Notificacion.objects.get(pk=n.pk).leida_en, primera)

    def test_no_se_toca_lo_de_otra_persona(self):
        n = aviso(self.otro, 1)
        self.assertFalse(servicio.marcar_leida(self.usuario, n.pk))
        self.assertFalse(servicio.eliminar(self.usuario, n.pk))
        self.assertIsNone(servicio.obtener(self.usuario, n.pk))
        self.assertFalse(Notificacion.objects.get(pk=n.pk).leida)

    def test_marcar_todas_solo_las_propias(self):
        aviso(self.usuario, 1)
        aviso(self.usuario, 2)
        ajeno = aviso(self.otro, 1)
        self.assertEqual(servicio.marcar_todas(self.usuario), 2)
        self.assertEqual(servicio.marcar_todas(self.usuario), 0)
        self.assertEqual(selector.cantidad_no_leidas(self.usuario), 0)
        self.assertFalse(Notificacion.objects.get(pk=ajeno.pk).leida)

    def test_eliminar(self):
        n = aviso(self.usuario, 1)
        self.assertTrue(servicio.eliminar(self.usuario, n.pk))
        self.assertFalse(servicio.eliminar(self.usuario, n.pk))

    def test_recientes_vienen_de_la_mas_nueva_y_con_limite(self):
        for i in range(1, 9):
            aviso(self.usuario, i)
        recientes = selector.recientes(self.usuario, 6)
        self.assertEqual(len(recientes), 6)
        self.assertEqual(recientes[0].titulo, "Aviso 8")


class PurgaTests(TestCase):
    def setUp(self):
        self.usuario = crear_cliente("a@example.com")
        self.ahora = timezone.now()

    def envejecer(self, n, dias):
        Notificacion.objects.filter(pk=n.pk).update(creada_en=self.ahora - timedelta(days=dias))

    def test_borra_leidas_viejas_y_cualquiera_muy_vieja(self):
        leida_vieja, leida_reciente, pendiente_vieja, pendiente_muy_vieja = (aviso(self.usuario, i) for i in range(1, 5))
        servicio.marcar_leida(self.usuario, leida_vieja.pk)
        servicio.marcar_leida(self.usuario, leida_reciente.pk)
        self.envejecer(leida_vieja, 100)
        self.envejecer(leida_reciente, 10)
        self.envejecer(pendiente_vieja, 100)
        self.envejecer(pendiente_muy_vieja, 400)
        self.assertEqual(servicio.purgar(self.ahora), 2)
        self.assertEqual(
            set(Notificacion.objects.values_list("pk", flat=True)), {leida_reciente.pk, pendiente_vieja.pk}
        )

    @override_settings(NOTIFICACIONES_RETENCION_DIAS=5)
    def test_la_retencion_se_puede_configurar(self):
        n = aviso(self.usuario, 1)
        servicio.marcar_leida(self.usuario, n.pk)
        self.envejecer(n, 6)
        self.assertEqual(servicio.purgar(self.ahora), 1)
