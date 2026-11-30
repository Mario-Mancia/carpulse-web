from django.test import TestCase

from apps.tickets.models import EstadoTicket
from apps.tickets.selectors import tickets as selector
from apps.tickets.services import tickets as servicio
from apps.tickets.tests.utiles import abrir, equipo
from apps.usuarios.tests.utiles import crear_cliente


class ClienteTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario, self.t1 = abrir(asunto="Primer problema")
        _, self.t2 = abrir(self.usuario, asunto="Segundo problema")
        servicio.cerrar_por_cliente(self.t2.pk, self.usuario)

    def test_filtros(self):
        cliente = self.usuario.cliente
        self.assertEqual([t.pk for t in selector.de_cliente(cliente)], [self.t1.pk])
        self.assertEqual([t.pk for t in selector.de_cliente(cliente, "cerrados")], [self.t2.pk])
        self.assertEqual(selector.de_cliente(cliente, "todos").count(), 2)
        self.assertEqual(selector.de_cliente(cliente, "raro").count(), 1)

    def test_nunca_devuelve_los_de_otro_cliente(self):
        otro = crear_cliente("otro@example.com")
        self.assertIsNone(selector.ticket_de_cliente(otro.cliente, self.t1.pk))
        self.assertEqual(selector.de_cliente(otro.cliente, "todos").count(), 0)
        self.assertEqual(selector.ticket_de_cliente(self.usuario.cliente, self.t1.pk), self.t1)

    def test_el_cliente_no_ve_notas_ni_eventos_internos(self):
        servicio.responder_personal(self.t1.pk, self.operador, "Nota privada", nota=True)
        servicio.asignar(self.t1.pk, self.operador, self.operador)
        servicio.responder_personal(self.t1.pk, self.operador, "Respuesta pública")
        cliente_ve = [m.texto for m in selector.mensajes_de(self.t1, para_personal=False)]
        equipo_ve = [m.texto for m in selector.mensajes_de(self.t1, para_personal=True)]
        self.assertNotIn("Nota privada", cliente_ve)
        self.assertIn("Respuesta pública", cliente_ve)
        self.assertFalse(any("tomó" in t for t in cliente_ve))
        self.assertIn("Nota privada", equipo_ve)
        self.assertTrue(any("tomó" in t for t in equipo_ve))


class GestionTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario, self.t1 = abrir(asunto="Falla el sensor")
        otro = crear_cliente("pedro@example.com", )
        _, self.t2 = abrir(otro, asunto="No puedo vincular mi tarjeta", categoria="dispositivo")
        servicio.asignar(self.t2.pk, self.operador, self.operador)
        servicio.cambiar_prioridad(self.t2.pk, self.operador, "alta")

    def ids(self, **filtros):
        return {t.pk for t in selector.para_gestion(self.operador, **filtros)}

    def test_por_defecto_sin_cerrar(self):
        servicio.cambiar_estado(self.t1.pk, self.operador, EstadoTicket.CERRADO)
        self.assertEqual(self.ids(), {self.t2.pk})
        self.assertEqual(self.ids(estado=""), {self.t1.pk, self.t2.pk})
        self.assertEqual(self.ids(estado="cerrado"), {self.t1.pk})

    def test_filtros(self):
        self.assertEqual(self.ids(asignacion="mios"), {self.t2.pk})
        self.assertEqual(self.ids(asignacion="sin_asignar"), {self.t1.pk})
        self.assertEqual(self.ids(prioridad="alta"), {self.t2.pk})
        self.assertEqual(self.ids(categoria="dispositivo"), {self.t2.pk})

    def test_busqueda(self):
        self.assertEqual(self.ids(q="sensor"), {self.t1.pk})
        self.assertEqual(self.ids(q="pedro@example"), {self.t2.pk})
        self.assertEqual(self.ids(q=f"T-{self.t1.pk:05d}"), {self.t1.pk})
        self.assertEqual(self.ids(q=f"#{self.t2.pk}"), {self.t2.pk})
        self.assertEqual(self.ids(q="nadie"), set())

    def test_resumen(self):
        r = selector.resumen_gestion()
        self.assertEqual((r["sin_asignar"], r["abiertos"], r["total"]), (1, 2, 2))

    def test_personal_activo(self):
        nombres = {u.correo for u in selector.personal_activo()}
        self.assertEqual(nombres, {"operador@example.com", "admin@example.com"})
        self.operador.is_active = False
        self.operador.save()
        self.assertEqual({u.correo for u in selector.personal_activo()}, {"admin@example.com"})

    def test_retroalimentacion(self):
        vacio = selector.retroalimentacion()
        self.assertEqual((vacio["total"], vacio["promedio"], vacio["satisfechos_texto"]), (0, None, "—"))
        for ticket, usuario, puntos in ((self.t1, self.usuario, 5), (self.t2, self.t2.cliente.usuario, 2)):
            servicio.cambiar_estado(ticket.pk, self.operador, EstadoTicket.RESUELTO)
            servicio.calificar(ticket.pk, usuario, puntos)
        r = selector.retroalimentacion()
        self.assertEqual((r["total"], r["promedio"], r["satisfechos"], r["sin_calificar"]), (2, 3.5, 50, 0))
        por_puntos = {fila["puntos"]: fila["cantidad"] for fila in r["distribucion"]}
        self.assertEqual(por_puntos, {5: 1, 4: 0, 3: 0, 2: 1, 1: 0})
        self.assertEqual(selector.calificados().count(), 2)
