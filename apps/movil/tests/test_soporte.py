from apps.control.tests.utiles import vehiculo_de_prueba
from apps.movil.tests.utiles import ApiTestCase
from apps.tickets.models import EstadoTicket, MensajeTicket, Ticket
from apps.tickets.services import tickets as servicio
from apps.tickets.tests.utiles import abrir, equipo


def nuevo(**cambios):
    datos = {
        "categoria": "tecnico",
        "asunto": "No enciende la luz MIL",
        "mensaje": "Se prende la luz del motor y no sé por qué.",
    }
    datos.update(cambios)
    return datos


class SoporteBase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.usuario, self.token = self.cliente_con_token()
        self.operador, self.administrador = equipo()

    def abrir(self, **extra):
        _, ticket = abrir(self.usuario, **extra)
        return ticket


class CrearTicketTests(SoporteBase):
    def test_exige_sesion(self):
        self.assertError(self.GET("soporte/tickets/"), 401, "no_autenticado")
        self.assertError(self.POST("soporte/tickets/", nuevo()), 401, "no_autenticado")

    def test_crear(self):
        r = self.POST("soporte/tickets/", nuevo(), self.token)
        self.assertEqual(r.status_code, 201, r.content)
        ticket = r.json()["ticket"]
        self.assertEqual(ticket["estado"], "abierto")
        self.assertEqual(ticket["categoria"], "tecnico")
        self.assertTrue(ticket["puede_responder"])
        self.assertFalse(ticket["puede_calificar"])
        self.assertIsNone(ticket["vehiculo"])
        self.assertEqual(len(ticket["mensajes"]), 1)
        self.assertTrue(ticket["mensajes"][0]["es_mio"])
        self.assertEqual(Ticket.objects.get().cliente, self.usuario.cliente)

    def test_con_un_vehiculo_propio(self):
        usuario, vehiculo = vehiculo_de_prueba("dueno@example.com")
        token = self.iniciar(usuario)
        r = self.POST("soporte/tickets/", nuevo(vehiculo=vehiculo.pk), token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["ticket"]["vehiculo"]["id"], vehiculo.pk)

    def test_con_un_vehiculo_ajeno(self):
        _, ajeno = vehiculo_de_prueba("otro@example.com")
        r = self.POST("soporte/tickets/", nuevo(vehiculo=ajeno.pk), self.token)
        error = self.assertError(r, 400, "datos_invalidos")
        self.assertIn("vehiculo", error["campos"])
        self.assertFalse(Ticket.objects.exists())

    def test_datos_invalidos(self):
        r = self.POST("soporte/tickets/", {"categoria": "magia", "asunto": "hey", "mensaje": "corto"}, self.token)
        error = self.assertError(r, 400, "datos_invalidos")
        for campo in ("categoria", "asunto", "mensaje"):
            self.assertIn(campo, error["campos"])
        self.assertFalse(Ticket.objects.exists())

    def test_limite_de_tickets_sin_resolver(self):
        for n in range(5):
            self.assertEqual(self.POST("soporte/tickets/", nuevo(asunto=f"Problema número {n}"), self.token).status_code, 201)
        r = self.POST("soporte/tickets/", nuevo(asunto="Uno más del límite"), self.token)
        self.assertError(r, 400, "regla_negocio")
        self.assertEqual(Ticket.objects.count(), 5)

    def test_un_ticket_cerrado_libera_cupo(self):
        for n in range(5):
            self.POST("soporte/tickets/", nuevo(asunto=f"Problema número {n}"), self.token)
        primero = Ticket.objects.order_by("pk").first()
        self.assertEqual(self.POST(f"soporte/tickets/{primero.pk}/cerrar/", {}, self.token).status_code, 200)
        self.assertEqual(self.POST("soporte/tickets/", nuevo(asunto="Ahora sí hay cupo"), self.token).status_code, 201)


class ListaYDetalleTests(SoporteBase):
    def test_lista_solo_los_propios(self):
        propio = self.abrir()
        otro, _ = vehiculo_de_prueba("otro@example.com")
        abrir(otro, asunto="Ticket de otra persona")
        r = self.GET("soporte/tickets/", self.token)
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual([t["id"] for t in datos["resultados"]], [propio.pk])
        self.assertEqual(datos["filtro"], "activos")
        self.assertEqual([f["valor"] for f in datos["filtros"]], ["activos", "cerrados", "todos"])
        self.assertNotIn("mensajes", datos["resultados"][0])

    def test_filtros(self):
        abierto = self.abrir(asunto="Este sigue abierto")
        cerrado = self.abrir(asunto="Este ya se cerró")
        servicio.cerrar_por_cliente(cerrado.pk, self.usuario)
        ids = lambda filtro: sorted(t["id"] for t in self.GET("soporte/tickets/", self.token, {"filtro": filtro}).json()["resultados"])
        self.assertEqual(ids("activos"), [abierto.pk])
        self.assertEqual(ids("cerrados"), [cerrado.pk])
        self.assertEqual(ids("todos"), sorted([abierto.pk, cerrado.pk]))
        self.assertEqual(ids("raro"), [abierto.pk])

    def test_detalle(self):
        ticket = self.abrir()
        r = self.GET(f"soporte/tickets/{ticket.pk}/", self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()["ticket"]
        self.assertEqual(datos["id"], ticket.pk)
        self.assertEqual(datos["numero"], f"T-{ticket.pk:05d}")
        self.assertEqual(datos["mensajes"][0]["tipo"], "cliente")
        self.assertIsNone(datos["atendido_por"])

    def test_el_ticket_de_otro_cliente_es_404(self):
        otro, _ = vehiculo_de_prueba("otro@example.com")
        _, ajeno = abrir(otro, asunto="Ticket de otra persona")
        ruta = f"soporte/tickets/{ajeno.pk}/"
        self.assertError(self.GET(ruta, self.token), 404, "no_encontrado")
        self.assertError(self.POST(ruta + "responder/", {"texto": "Hola"}, self.token), 404, "no_encontrado")
        self.assertError(self.POST(ruta + "cerrar/", {}, self.token), 404, "no_encontrado")
        self.assertError(self.POST(ruta + "calificar/", {"puntos": 5}, self.token), 404, "no_encontrado")
        ajeno.refresh_from_db()
        self.assertEqual(ajeno.estado, EstadoTicket.ABIERTO)

    def test_las_notas_internas_no_se_ven(self):
        ticket = self.abrir()
        servicio.responder_personal(ticket.pk, self.operador, "Nota solo para el equipo", nota=True)
        servicio.responder_personal(ticket.pk, self.operador, "Hola, ya lo estamos revisando.")
        r = self.GET(f"soporte/tickets/{ticket.pk}/", self.token)
        textos = [m["texto"] for m in r.json()["ticket"]["mensajes"]]
        self.assertNotIn("Nota solo para el equipo", textos)
        self.assertIn("Hola, ya lo estamos revisando.", textos)
        self.assertEqual(r.json()["ticket"]["atendido_por"], self.operador.nombres)
        self.assertEqual(r.json()["ticket"]["estado"], "esperando_cliente")
        equipo_msg = [m for m in r.json()["ticket"]["mensajes"] if m["tipo"] == "personal"][0]
        self.assertFalse(equipo_msg["es_mio"])


class ResponderCerrarCalificarTests(SoporteBase):
    def test_responder(self):
        ticket = self.abrir()
        servicio.responder_personal(ticket.pk, self.operador, "¿Desde cuándo pasa?")
        r = self.POST(f"soporte/tickets/{ticket.pk}/responder/", {"texto": "Desde ayer por la tarde."}, self.token)
        self.assertEqual(r.status_code, 201, r.content)
        datos = r.json()["ticket"]
        self.assertEqual(datos["mensajes"][-1]["texto"], "Desde ayer por la tarde.")
        self.assertTrue(datos["mensajes"][-1]["es_mio"])
        self.assertEqual(datos["estado"], "en_proceso")

    def test_responder_con_texto_invalido(self):
        ticket = self.abrir()
        error = self.assertError(self.POST(f"soporte/tickets/{ticket.pk}/responder/", {"texto": "x"}, self.token), 400, "datos_invalidos")
        self.assertIn("texto", error["campos"])
        self.assertEqual(MensajeTicket.objects.filter(ticket=ticket).count(), 1)

    def test_responder_a_un_ticket_cerrado(self):
        ticket = self.abrir()
        servicio.cerrar_por_cliente(ticket.pk, self.usuario)
        r = self.POST(f"soporte/tickets/{ticket.pk}/responder/", {"texto": "¿Sigue abierto?"}, self.token)
        self.assertError(r, 400, "regla_negocio")

    def test_responder_a_un_ticket_resuelto_lo_reabre(self):
        ticket = self.abrir()
        servicio.cambiar_estado(ticket.pk, self.operador, EstadoTicket.RESUELTO)
        r = self.POST(f"soporte/tickets/{ticket.pk}/responder/", {"texto": "Todavía falla, por favor revisen."}, self.token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotEqual(r.json()["ticket"]["estado"], "resuelto")

    def test_cerrar(self):
        ticket = self.abrir()
        r = self.POST(f"soporte/tickets/{ticket.pk}/cerrar/", {}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()["ticket"]
        self.assertEqual(datos["estado"], "cerrado")
        self.assertFalse(datos["puede_responder"])
        self.assertTrue(datos["puede_calificar"])
        self.assertIsNotNone(datos["cerrado_en"])
        self.assertError(self.POST(f"soporte/tickets/{ticket.pk}/cerrar/", {}, self.token), 400, "regla_negocio")

    def test_calificar_un_ticket_resuelto(self):
        ticket = self.abrir()
        servicio.cambiar_estado(ticket.pk, self.operador, EstadoTicket.RESUELTO)
        r = self.POST(f"soporte/tickets/{ticket.pk}/calificar/", {"puntos": 4, "comentario": "Muy amables"}, self.token)
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()["ticket"]
        self.assertEqual(datos["calificacion"], 4)
        self.assertEqual(datos["comentario_calificacion"], "Muy amables")
        self.assertFalse(datos["puede_calificar"])

    def test_calificar_solo_una_vez(self):
        ticket = self.abrir()
        servicio.cambiar_estado(ticket.pk, self.operador, EstadoTicket.RESUELTO)
        self.POST(f"soporte/tickets/{ticket.pk}/calificar/", {"puntos": 5}, self.token)
        r = self.POST(f"soporte/tickets/{ticket.pk}/calificar/", {"puntos": 1}, self.token)
        self.assertError(r, 400, "regla_negocio")
        ticket.refresh_from_db()
        self.assertEqual(ticket.calificacion, 5)

    def test_no_se_califica_antes_de_resolver(self):
        ticket = self.abrir()
        r = self.POST(f"soporte/tickets/{ticket.pk}/calificar/", {"puntos": 5}, self.token)
        self.assertError(r, 400, "regla_negocio")
        ticket.refresh_from_db()
        self.assertIsNone(ticket.calificacion)

    def test_calificacion_invalida(self):
        ticket = self.abrir()
        servicio.cambiar_estado(ticket.pk, self.operador, EstadoTicket.RESUELTO)
        for puntos in (0, 6, "abc", None):
            with self.subTest(puntos=puntos):
                r = self.POST(f"soporte/tickets/{ticket.pk}/calificar/", {"puntos": puntos}, self.token)
                error = self.assertError(r, 400, "datos_invalidos")
                self.assertIn("puntos", error["campos"])
        ticket.refresh_from_db()
        self.assertIsNone(ticket.calificacion)
