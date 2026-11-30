from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.control.tests.utiles import vehiculo_de_prueba
from apps.notificaciones.models import Notificacion
from apps.tickets.models import EstadoTicket, MensajeTicket, Ticket, TipoMensaje
from apps.tickets.services import tickets as servicio
from apps.tickets.services.tickets import ErrorTickets
from apps.tickets.tests.utiles import abrir, equipo
from apps.usuarios.tests.utiles import crear_cliente


class ModeloTests(TestCase):
    def test_numero_y_texto(self):
        _, ticket = abrir()
        self.assertEqual(ticket.numero, f"T-{ticket.pk:05d}")
        self.assertIn("T-", str(ticket))

    def test_una_nota_debe_ser_interna(self):
        _, ticket = abrir()
        with self.assertRaises(IntegrityError), transaction.atomic():
            MensajeTicket.objects.bulk_create(
                [MensajeTicket(ticket=ticket, tipo=TipoMensaje.NOTA, interno=False, texto="x")]
            )

    def test_la_calificacion_va_de_1_a_5(self):
        _, ticket = abrir()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ticket.objects.filter(pk=ticket.pk).update(calificacion=6)


class CrearTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario = crear_cliente("carla@example.com")

    def test_crea_el_ticket_con_su_primer_mensaje(self):
        _, ticket = abrir(self.usuario)
        self.assertEqual(ticket.estado, EstadoTicket.ABIERTO)
        primero = ticket.mensajes.get()
        self.assertEqual((primero.tipo, primero.autor), (TipoMensaje.CLIENTE, self.usuario))

    def test_avisa_a_todo_el_equipo(self):
        _, ticket = abrir(self.usuario)
        for persona in (self.operador, self.admin):
            n = Notificacion.objects.get(usuario=persona, tipo="ticket")
            self.assertIn(ticket.numero, n.titulo)
            self.assertEqual(n.enlace, f"/gestion/tickets/{ticket.pk}/")
        self.assertFalse(Notificacion.objects.filter(usuario=self.usuario).exists())

    def test_con_vehiculo_propio(self):
        usuario, vehiculo = vehiculo_de_prueba("dueno@example.com")
        _, ticket = abrir(usuario, vehiculo=vehiculo)
        self.assertEqual(ticket.vehiculo, vehiculo)

    def test_rechaza_vehiculo_ajeno_y_categoria_invalida(self):
        _, vehiculo = vehiculo_de_prueba("otro@example.com")
        with self.assertRaises(ErrorTickets):
            abrir(self.usuario, vehiculo=vehiculo)
        with self.assertRaises(ErrorTickets):
            abrir(self.usuario, categoria="inventada")
        self.assertEqual(Ticket.objects.count(), 0)

    def test_limite_de_tickets_sin_resolver(self):
        for i in range(servicio.TICKETS_ACTIVOS_MAXIMO):
            abrir(self.usuario, asunto=f"Problema número {i}")
        with self.assertRaises(ErrorTickets):
            abrir(self.usuario, asunto="Uno más de la cuenta")

    def test_un_ticket_resuelto_no_cuenta_para_el_limite(self):
        for i in range(servicio.TICKETS_ACTIVOS_MAXIMO):
            abrir(self.usuario, asunto=f"Problema número {i}")
        primero = Ticket.objects.filter(cliente=self.usuario.cliente).last()
        servicio.cambiar_estado(primero.pk, self.operador, EstadoTicket.RESUELTO)
        abrir(self.usuario, asunto="Ahora sí cabe otro")

    def test_textos_vacios_no_crean_nada(self):
        with self.assertRaises(ValidationError):
            abrir(self.usuario, asunto="   ")
        with self.assertRaises(ValidationError):
            abrir(self.usuario, mensaje="   ")
        self.assertEqual(Ticket.objects.count(), 0)
        self.assertEqual(MensajeTicket.objects.count(), 0)

    def test_limite_de_mensajes_por_hora(self):
        _, ticket = abrir(self.usuario)
        for i in range(servicio.MENSAJES_POR_HORA - 1):
            servicio.responder_cliente(ticket.pk, self.usuario, f"Mensaje {i}")
        with self.assertRaises(ErrorTickets):
            servicio.responder_cliente(ticket.pk, self.usuario, "Ya son muchos")

    def test_un_fallo_de_avisos_no_impide_abrir_el_ticket(self):
        from unittest import mock

        with mock.patch("apps.tickets.services.avisos.crear", side_effect=RuntimeError("boom")):
            with self.assertLogs("apps.notificaciones.services.avisos", level="ERROR"):
                _, ticket = abrir(self.usuario)
        self.assertTrue(Ticket.objects.filter(pk=ticket.pk).exists())


class ClienteTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario, self.ticket = abrir()

    def test_otro_cliente_no_puede_responder_ni_cerrar_ni_calificar(self):
        intruso = crear_cliente("intruso@example.com")
        with self.assertRaises(ErrorTickets):
            servicio.responder_cliente(self.ticket.pk, intruso, "Hola")
        with self.assertRaises(ErrorTickets):
            servicio.cerrar_por_cliente(self.ticket.pk, intruso)
        with self.assertRaises(ErrorTickets):
            servicio.calificar(self.ticket.pk, intruso, 5)

    def test_responder_sin_responsable_avisa_a_todo_el_equipo(self):
        mensaje = servicio.responder_cliente(self.ticket.pk, self.usuario, "¿Alguna novedad?")
        self.assertEqual(mensaje.tipo, TipoMensaje.CLIENTE)
        self.assertEqual(Notificacion.objects.filter(clave__startswith=f"tck:{self.ticket.pk}:cli:").count(), 2)

    def test_responder_con_responsable_avisa_solo_a_esa_persona(self):
        servicio.asignar(self.ticket.pk, self.operador, self.operador)
        servicio.responder_cliente(self.ticket.pk, self.usuario, "¿Alguna novedad?")
        avisos = Notificacion.objects.filter(clave__startswith=f"tck:{self.ticket.pk}:cli:")
        self.assertEqual([n.usuario for n in avisos], [self.operador])

    def test_responder_a_un_ticket_que_esperaba_lo_vuelve_a_abrir(self):
        servicio.responder_personal(self.ticket.pk, self.operador, "Prueba reiniciar el dispositivo.")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, EstadoTicket.ESPERANDO)
        servicio.responder_cliente(self.ticket.pk, self.usuario, "Ya lo reinicié.")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, EstadoTicket.EN_PROCESO)

    def test_responder_a_uno_resuelto_lo_reabre(self):
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.RESUELTO)
        servicio.responder_cliente(self.ticket.pk, self.usuario, "Sigue pasando.")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, EstadoTicket.ABIERTO)
        self.assertIsNone(self.ticket.resuelto_en)
        self.assertTrue(self.ticket.mensajes.filter(tipo=TipoMensaje.EVENTO, texto__icontains="reabrió").exists())

    def test_no_se_responde_a_un_ticket_cerrado(self):
        servicio.cerrar_por_cliente(self.ticket.pk, self.usuario)
        with self.assertRaises(ErrorTickets):
            servicio.responder_cliente(self.ticket.pk, self.usuario, "¿Hola?")

    def test_cerrar(self):
        servicio.cerrar_por_cliente(self.ticket.pk, self.usuario)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, EstadoTicket.CERRADO)
        self.assertIsNotNone(self.ticket.cerrado_en)
        with self.assertRaises(ErrorTickets):
            servicio.cerrar_por_cliente(self.ticket.pk, self.usuario)

    def test_calificar_una_vez_y_solo_si_esta_resuelto(self):
        with self.assertRaises(ErrorTickets):
            servicio.calificar(self.ticket.pk, self.usuario, 5)
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.RESUELTO)
        for malo in (0, 6, "x", None):
            with self.subTest(malo=malo), self.assertRaises(ErrorTickets):
                servicio.calificar(self.ticket.pk, self.usuario, malo)
        servicio.calificar(self.ticket.pk, self.usuario, "4", "  Buena atención  ")
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.calificacion, self.ticket.comentario_calificacion), (4, "Buena atención"))
        self.assertIsNotNone(self.ticket.calificado_en)
        with self.assertRaises(ErrorTickets):
            servicio.calificar(self.ticket.pk, self.usuario, 5)


class EquipoTests(TestCase):
    def setUp(self):
        self.operador, self.admin = equipo()
        self.usuario, self.ticket = abrir()

    def test_un_cliente_no_puede_usar_las_acciones_del_equipo(self):
        for accion in (
            lambda: servicio.responder_personal(self.ticket.pk, self.usuario, "Hola"),
            lambda: servicio.cambiar_estado(self.ticket.pk, self.usuario, EstadoTicket.RESUELTO),
            lambda: servicio.cambiar_prioridad(self.ticket.pk, self.usuario, "alta"),
            lambda: servicio.asignar(self.ticket.pk, self.usuario, self.usuario),
        ):
            with self.assertRaises(ErrorTickets):
                accion()

    def test_responder_toma_el_ticket_y_avisa_al_cliente_con_correo(self):
        mensaje = servicio.responder_personal(self.ticket.pk, self.operador, "Revisemos el sensor.")
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.asignado_a, self.ticket.estado), (self.operador, EstadoTicket.ESPERANDO))
        self.assertEqual(mensaje.tipo, TipoMensaje.PERSONAL)
        n = Notificacion.objects.get(usuario=self.usuario, tipo="ticket")
        self.assertEqual(n.enlace, f"/cliente/soporte/{self.ticket.pk}/")
        self.assertTrue(n.correo_pendiente)

    def test_sin_correo_si_el_cliente_lo_desactivo(self):
        cliente = self.usuario.cliente
        cliente.notificar_correo = False
        cliente.save()
        servicio.responder_personal(self.ticket.pk, self.operador, "Revisemos el sensor.")
        self.assertFalse(Notificacion.objects.get(usuario=self.usuario).correo_pendiente)

    def test_la_nota_interna_no_cambia_nada_ni_avisa(self):
        servicio.responder_personal(self.ticket.pk, self.operador, "Parece el sensor ECT.", nota=True)
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.estado, self.ticket.asignado_a), (EstadoTicket.ABIERTO, None))
        nota = self.ticket.mensajes.get(tipo=TipoMensaje.NOTA)
        self.assertTrue(nota.interno)
        self.assertFalse(Notificacion.objects.filter(usuario=self.usuario).exists())

    def test_no_se_responde_en_publico_a_un_ticket_cerrado_pero_si_se_anota(self):
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.CERRADO)
        with self.assertRaises(ErrorTickets):
            servicio.responder_personal(self.ticket.pk, self.operador, "Hola")
        servicio.responder_personal(self.ticket.pk, self.operador, "Cerrado por duplicado.", nota=True)

    def test_estados_y_fechas(self):
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.EN_PROCESO)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.asignado_a, self.operador)
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.RESUELTO)
        self.ticket.refresh_from_db()
        self.assertIsNotNone(self.ticket.resuelto_en)
        self.assertIn("resuelto", Notificacion.objects.get(usuario=self.usuario).titulo)
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.CERRADO)
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.ABIERTO)
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.estado, self.ticket.resuelto_en, self.ticket.cerrado_en), (EstadoTicket.ABIERTO, None, None))

    def test_estado_repetido_o_invalido(self):
        with self.assertRaises(ErrorTickets):
            servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.ABIERTO)
        with self.assertRaises(ErrorTickets):
            servicio.cambiar_estado(self.ticket.pk, self.operador, "inventado")

    def test_prioridad(self):
        servicio.cambiar_prioridad(self.ticket.pk, self.operador, "alta")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.prioridad, "alta")
        with self.assertRaises(ErrorTickets):
            servicio.cambiar_prioridad(self.ticket.pk, self.operador, "alta")
        with self.assertRaises(ErrorTickets):
            servicio.cambiar_prioridad(self.ticket.pk, self.operador, "urgentisima")

    def test_el_operador_solo_toma_o_suelta(self):
        servicio.asignar(self.ticket.pk, self.operador, self.operador)
        with self.assertRaises(ErrorTickets):
            servicio.asignar(self.ticket.pk, self.operador, self.operador)
        servicio.asignar(self.ticket.pk, self.operador, None)
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.asignado_a)
        with self.assertRaises(ErrorTickets):
            servicio.asignar(self.ticket.pk, self.operador, self.admin)

    def test_el_operador_no_suelta_el_de_otro(self):
        servicio.asignar(self.ticket.pk, self.admin, self.admin)
        with self.assertRaises(ErrorTickets):
            servicio.asignar(self.ticket.pk, self.operador, None)

    def test_el_administrador_asigna_a_otro_y_este_recibe_aviso(self):
        servicio.asignar(self.ticket.pk, self.admin, self.operador)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.asignado_a, self.operador)
        self.assertTrue(Notificacion.objects.filter(usuario=self.operador, clave__contains=":asig:").exists())
        servicio.asignar(self.ticket.pk, self.admin, None)

    def test_no_se_asigna_a_un_cliente_ni_a_un_inactivo(self):
        with self.assertRaises(ErrorTickets):
            servicio.asignar(self.ticket.pk, self.admin, self.usuario)
        self.operador.is_active = False
        self.operador.save()
        with self.assertRaises(ErrorTickets):
            servicio.asignar(self.ticket.pk, self.admin, self.operador)

    def test_los_eventos_de_asignacion_y_prioridad_son_internos(self):
        servicio.asignar(self.ticket.pk, self.operador, self.operador)
        servicio.cambiar_prioridad(self.ticket.pk, self.operador, "alta")
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.EN_PROCESO)
        eventos = list(self.ticket.mensajes.filter(tipo=TipoMensaje.EVENTO))
        self.assertTrue(all(e.interno for e in eventos if "estado" not in e.texto))
        self.assertTrue(any(not e.interno and "estado" in e.texto for e in eventos))


class AutocierreTests(TestCase):
    def setUp(self):
        self.operador, _ = equipo()
        self.usuario, self.ticket = abrir()

    def test_cierra_los_resueltos_viejos_y_deja_los_recientes(self):
        servicio.cambiar_estado(self.ticket.pk, self.operador, EstadoTicket.RESUELTO)
        _, reciente = abrir(self.usuario, asunto="Otro problema distinto")
        servicio.cambiar_estado(reciente.pk, self.operador, EstadoTicket.RESUELTO)
        Ticket.objects.filter(pk=self.ticket.pk).update(resuelto_en=timezone.now() - timedelta(days=8))
        self.assertEqual(servicio.cerrar_resueltos_inactivos(), 1)
        self.ticket.refresh_from_db()
        reciente.refresh_from_db()
        self.assertEqual((self.ticket.estado, reciente.estado), (EstadoTicket.CERRADO, EstadoTicket.RESUELTO))
        self.assertTrue(self.ticket.mensajes.filter(texto__icontains="automáticamente", autor=None).exists())
        self.assertEqual(servicio.cerrar_resueltos_inactivos(), 0)
