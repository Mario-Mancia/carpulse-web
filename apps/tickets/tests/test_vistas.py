from django.test import Client, TestCase
from django.urls import reverse

from apps.notificaciones.models import Notificacion
from apps.tickets.models import EstadoTicket, Ticket
from apps.tickets.services import tickets as servicio
from apps.tickets.tests.utiles import abrir, entrar, equipo
from apps.usuarios.tests.utiles import crear_cliente


class AccesoTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario, self.ticket = abrir()

    def test_sin_sesion_va_al_login(self):
        for url in (
            reverse("customer:soporte"),
            reverse("customer:ticket_detalle", args=[self.ticket.pk]),
            reverse("gestion:tickets"),
            reverse("gestion:ticket_detalle", args=[self.ticket.pk]),
            reverse("gestion:retroalimentacion"),
        ):
            with self.subTest(url=url):
                r = Client().get(url)
                self.assertEqual(r.status_code, 302)
                self.assertIn(reverse("account_login"), r["Location"])

    def test_el_cliente_no_entra_a_gestion(self):
        c = entrar(self.usuario)
        for nombre, args in (("tickets", []), ("ticket_detalle", [self.ticket.pk]), ("retroalimentacion", [])):
            self.assertEqual(c.get(reverse(f"gestion:{nombre}", args=args)).status_code, 403)
        self.assertEqual(c.post(reverse("gestion:ticket_estado", args=[self.ticket.pk]), {"estado": "resuelto"}).status_code, 403)

    def test_el_equipo_no_entra_al_soporte_del_cliente(self):
        c = entrar(self.operador)
        self.assertEqual(c.get(reverse("customer:soporte")).status_code, 403)
        self.assertEqual(c.get(reverse("customer:ticket_detalle", args=[self.ticket.pk])).status_code, 403)

    def test_las_acciones_solo_aceptan_post(self):
        c = entrar(self.usuario)
        for nombre in ("ticket_responder", "ticket_cerrar", "ticket_calificar"):
            self.assertEqual(c.get(reverse(f"customer:{nombre}", args=[self.ticket.pk])).status_code, 405)
        e = entrar(self.operador)
        for nombre in ("ticket_responder", "ticket_estado", "ticket_prioridad", "ticket_asignar"):
            self.assertEqual(e.get(reverse(f"gestion:{nombre}", args=[self.ticket.pk])).status_code, 405)

    def test_la_navegacion_muestra_soporte(self):
        self.assertContains(entrar(self.usuario).get(reverse("customer:panel")), reverse("customer:soporte"))
        self.assertContains(entrar(self.operador).get(reverse("gestion:panel")), reverse("gestion:tickets"))


class ClienteTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario = crear_cliente("carla@example.com")
        self.c = entrar(self.usuario)

    def test_lista_vacia_y_con_tickets(self):
        self.assertContains(self.c.get(reverse("customer:soporte")), "No tienes tickets")
        _, ticket = abrir(self.usuario)
        r = self.c.get(reverse("customer:soporte"))
        self.assertContains(r, ticket.asunto)
        self.assertContains(r, ticket.numero)

    def test_no_se_ven_los_de_otros(self):
        _, ajeno = abrir(crear_cliente("otro@example.com"), asunto="Asunto privado del otro")
        self.assertNotContains(self.c.get(reverse("customer:soporte")), "Asunto privado del otro")
        self.assertEqual(self.c.get(reverse("customer:ticket_detalle", args=[ajeno.pk])).status_code, 404)
        for nombre, datos in (("ticket_responder", {"texto": "Hola"}), ("ticket_cerrar", {}), ("ticket_calificar", {"puntos": "5"})):
            self.assertEqual(self.c.post(reverse(f"customer:{nombre}", args=[ajeno.pk]), datos).status_code, 404)

    def test_abrir_un_ticket(self):
        datos = {"categoria": "tecnico", "vehiculo": "", "asunto": "La luz MIL no se apaga", "mensaje": "Ya reinicié el dispositivo dos veces."}
        r = self.c.post(reverse("customer:ticket_nuevo"), datos)
        ticket = Ticket.objects.get(cliente=self.usuario.cliente)
        self.assertRedirects(r, reverse("customer:ticket_detalle", args=[ticket.pk]), fetch_redirect_response=False)
        self.assertEqual(ticket.mensajes.count(), 1)

    def test_formulario_invalido_vuelve_con_error(self):
        r = self.c.post(reverse("customer:ticket_nuevo"), {"categoria": "tecnico", "asunto": "x", "mensaje": "corto"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_no_se_puede_usar_un_vehiculo_ajeno(self):
        from apps.control.tests.utiles import vehiculo_de_prueba

        _, ajeno = vehiculo_de_prueba("dueno@example.com")
        datos = {"categoria": "tecnico", "vehiculo": str(ajeno.pk), "asunto": "Vehículo que no es mío", "mensaje": "Probando con un vehículo ajeno."}
        self.assertEqual(self.c.post(reverse("customer:ticket_nuevo"), datos).status_code, 400)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_el_limite_se_muestra_como_error(self):
        for i in range(5):
            abrir(self.usuario, asunto=f"Problema número {i}")
        datos = {"categoria": "otro", "vehiculo": "", "asunto": "Otro problema más", "mensaje": "Este ya no debería entrar."}
        r = self.c.post(reverse("customer:ticket_nuevo"), datos)
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "tickets sin resolver", status_code=400)

    def test_detalle_responder_y_cerrar(self):
        _, ticket = abrir(self.usuario)
        servicio.responder_personal(ticket.pk, self.operador, "Nota que no debe verse", nota=True)
        servicio.responder_personal(ticket.pk, self.operador, "Reinicia el dispositivo, por favor.")
        r = self.c.get(reverse("customer:ticket_detalle", args=[ticket.pk]))
        self.assertContains(r, "Reinicia el dispositivo")
        self.assertNotContains(r, "Nota que no debe verse")
        self.assertNotContains(r, "Nota interna")
        r = self.c.post(reverse("customer:ticket_responder", args=[ticket.pk]), {"texto": "Listo, ya lo hice."})
        self.assertRedirects(r, reverse("customer:ticket_detalle", args=[ticket.pk]), fetch_redirect_response=False)
        self.assertEqual(self.c.post(reverse("customer:ticket_responder", args=[ticket.pk]), {"texto": ""}).status_code, 400)
        self.c.post(reverse("customer:ticket_cerrar", args=[ticket.pk]))
        ticket.refresh_from_db()
        self.assertEqual(ticket.estado, EstadoTicket.CERRADO)
        self.assertContains(self.c.get(reverse("customer:ticket_detalle", args=[ticket.pk])), "está cerrado")

    def test_calificar(self):
        _, ticket = abrir(self.usuario)
        servicio.cambiar_estado(ticket.pk, self.operador, EstadoTicket.RESUELTO)
        r = self.c.get(reverse("customer:ticket_detalle", args=[ticket.pk]))
        self.assertContains(r, "¿Qué tal fue la atención?")
        self.assertEqual(self.c.post(reverse("customer:ticket_calificar", args=[ticket.pk]), {"puntos": "9"}).status_code, 400)
        self.c.post(reverse("customer:ticket_calificar", args=[ticket.pk]), {"puntos": "5", "comentario": "Rápidos y claros"})
        ticket.refresh_from_db()
        self.assertEqual(ticket.calificacion, 5)
        r = self.c.get(reverse("customer:ticket_detalle", args=[ticket.pk]))
        self.assertContains(r, "Tu calificación")
        self.assertContains(r, "Rápidos y claros")

    def test_la_respuesta_del_equipo_aparece_en_la_campana(self):
        _, ticket = abrir(self.usuario)
        servicio.responder_personal(ticket.pk, self.operador, "Hola, ya lo revisamos.")
        r = self.c.get(reverse("notificaciones:recientes"))
        self.assertContains(r, "Respondimos tu ticket")
        self.assertContains(r, reverse("notificaciones:abrir", args=[Notificacion.objects.get(usuario=self.usuario).pk]))


class GestionTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario, self.ticket = abrir()
        self.o = entrar(self.operador)
        self.a = entrar(self.admin)

    def test_lista_con_filtros(self):
        r = self.o.get(reverse("gestion:tickets"))
        self.assertContains(r, self.ticket.asunto)
        self.assertContains(r, "carla@example.com")
        self.assertNotContains(self.o.get(reverse("gestion:tickets"), {"estado": "cerrado"}), self.ticket.asunto)
        self.assertContains(self.o.get(reverse("gestion:tickets"), {"estado": "", "q": "luz MIL"}), self.ticket.asunto)
        self.assertNotContains(self.o.get(reverse("gestion:tickets"), {"asignacion": "mios"}), self.ticket.asunto)

    def test_detalle_muestra_al_cliente_y_el_formulario(self):
        r = self.o.get(reverse("gestion:ticket_detalle", args=[self.ticket.pk]))
        self.assertContains(r, "Carla")
        self.assertContains(r, "Guardar nota interna")
        self.assertContains(r, "Tomar ticket")
        self.assertEqual(self.o.get(reverse("gestion:ticket_detalle", args=[999999])).status_code, 404)

    def test_el_administrador_ve_el_selector_de_responsable(self):
        self.assertContains(self.a.get(reverse("gestion:ticket_detalle", args=[self.ticket.pk])), 'name="asignado"')
        self.assertNotContains(self.o.get(reverse("gestion:ticket_detalle", args=[self.ticket.pk])), 'id="asignado"')

    def test_responder_y_anotar(self):
        url = reverse("gestion:ticket_responder", args=[self.ticket.pk])
        self.o.post(url, {"texto": "Estamos revisando.", "accion": "responder"})
        self.o.post(url, {"texto": "Mirar sensor ECT.", "accion": "nota"})
        self.assertEqual(self.ticket.mensajes.filter(tipo="personal").count(), 1)
        self.assertEqual(self.ticket.mensajes.filter(tipo="nota").count(), 1)
        self.assertEqual(self.o.post(url, {"texto": "", "accion": "responder"}).status_code, 400)

    def test_cambiar_estado_prioridad_y_responsable(self):
        self.o.post(reverse("gestion:ticket_estado", args=[self.ticket.pk]), {"estado": "resuelto"})
        self.o.post(reverse("gestion:ticket_prioridad", args=[self.ticket.pk]), {"prioridad": "alta"})
        self.o.post(reverse("gestion:ticket_asignar", args=[self.ticket.pk]), {"asignado": "yo"})
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.estado, self.ticket.prioridad, self.ticket.asignado_a), ("resuelto", "alta", self.operador))

    def test_un_valor_invalido_se_avisa_y_no_cambia_nada(self):
        r = self.o.post(reverse("gestion:ticket_estado", args=[self.ticket.pk]), {"estado": "inventado"}, follow=True)
        self.assertContains(r, "Elige una opción válida")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, "abierto")

    def test_el_operador_no_puede_asignar_a_otro_pero_el_administrador_si(self):
        url = reverse("gestion:ticket_asignar", args=[self.ticket.pk])
        r = self.o.post(url, {"asignado": str(self.admin.pk)}, follow=True)
        self.assertContains(r, "Solo un administrador")
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.asignado_a)
        self.a.post(url, {"asignado": str(self.operador.pk)})
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.asignado_a, self.operador)
        self.assertContains(self.o.get(reverse("notificaciones:lista")), "Te asignaron el ticket")

    def test_retroalimentacion(self):
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.RESUELTO)
        self.assertContains(self.o.get(reverse("gestion:retroalimentacion")), "Todavía no hay calificaciones")
        servicio.calificar(self.ticket.pk, self.usuario, 4, "Muy amables")
        r = self.o.get(reverse("gestion:retroalimentacion"))
        self.assertContains(r, "Muy amables")
        self.assertContains(r, "4.0")

    def test_el_panel_de_gestion_muestra_los_tickets(self):
        r = self.o.get(reverse("gestion:panel"))
        self.assertContains(r, "Sin responsable")
        self.assertContains(r, reverse("gestion:tickets"))

    def test_el_nuevo_ticket_llega_a_la_campana_del_equipo(self):
        self.assertContains(self.o.get(reverse("notificaciones:recientes")), "Ticket nuevo")


class ComandoTests(TestCase):
    def test_el_comando_cierra_resueltos_viejos(self):
        from datetime import timedelta
        from io import StringIO

        from django.core.management import call_command
        from django.utils import timezone

        operador, _ = equipo()
        _, ticket = abrir()
        servicio.cambiar_estado(ticket.pk, operador, EstadoTicket.RESUELTO)
        Ticket.objects.filter(pk=ticket.pk).update(resuelto_en=timezone.now() - timedelta(days=9))
        salida = StringIO()
        call_command("procesar_notificaciones", "--sin-recordatorios", "--sin-correo", "--sin-limpieza", stdout=salida)
        self.assertIn("Tickets cerrados automáticamente: 1", salida.getvalue())
        call_command("procesar_notificaciones", "--sin-recordatorios", "--sin-correo", "--sin-limpieza", "--sin-tickets", stdout=StringIO())
