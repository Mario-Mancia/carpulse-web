from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from apps.telemetria.models import Sincronizacion
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta
from apps.usuarios.constants import ESTADO_SUSPENDIDO
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_operador


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.admin_u = crear_administrador()
        self.operador_u = crear_operador()
        self.admin = entrar(self.admin_u)
        self.operador = entrar(self.operador_u)
        self.cliente_u, self.dispositivo, _ = cliente_con_dispositivo()
        self.cliente_id = self.cliente_u.cliente.pk

    def url(self, nombre, *args):
        return reverse(f"gestion:{nombre}", args=args)


class PanelGestionDisenoTests(Base):
    def test_panel_muestra_indicadores_y_accesos(self):
        respuesta = self.operador.get(self.url("panel"))
        self.assertContains(respuesta, "kpi-icono")
        self.assertContains(respuesta, "tarjeta-acceso")
        self.assertContains(respuesta, self.url("dispositivos"))
        self.assertContains(respuesta, self.url("clientes"))

    def test_los_accesos_de_administracion_son_solo_del_administrador(self):
        for nombre in ("empleados", "lotes", "auditoria", "configuracion"):
            self.assertNotContains(self.operador.get(self.url("panel")), f'href="{self.url(nombre)}"')
            self.assertContains(self.admin.get(self.url("panel")), f'href="{self.url(nombre)}"')

    def test_panel_carga_el_script_de_copiar(self):
        self.assertContains(self.operador.get(self.url("panel")), "js/panel.js")


class DispositivosDisenoTests(Base):
    def test_detalle_para_administrador_tiene_acciones_y_alertas(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        Sincronizacion.objects.create(dispositivo=self.dispositivo, eventos_recibidos=1, eventos_nuevos=1)
        respuesta = self.admin.get(self.url("dispositivo_detalle", self.dispositivo.pk))
        self.assertContains(respuesta, "Desvincular")
        self.assertContains(respuesta, "Ver historial de alertas")
        self.assertContains(respuesta, "Alertas (")
        self.assertContains(respuesta, "linea-tiempo")

    def test_detalle_para_operador_no_ofrece_desvincular_ni_historial(self):
        respuesta = self.operador.get(self.url("dispositivo_detalle", self.dispositivo.pk))
        self.assertNotContains(respuesta, "Desvincular")
        self.assertNotContains(respuesta, "Ver historial de alertas")
        self.assertContains(respuesta, "Sincronizaciones (24 h)")

    def test_pagina_de_alertas_vacia_con_filtro(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        respuesta = self.admin.get(self.url("dispositivo_alertas", self.dispositivo.pk), {"severidad": "1"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "No hay alertas con ese filtro.")


class CuentasDisenoTests(Base):
    def test_clientes_muestra_avatar_y_filtro_vacio(self):
        respuesta = self.operador.get(self.url("clientes"))
        self.assertContains(respuesta, "avatar-chico")
        self.assertContains(respuesta, self.cliente_u.correo)
        vacio = self.operador.get(self.url("clientes"), {"q": "zzz-no-existe"})
        self.assertContains(vacio, "No hay clientes con ese filtro.")

    def test_cliente_activo_ofrece_suspender(self):
        respuesta = self.operador.get(self.url("cliente_detalle", self.cliente_id))
        self.assertContains(respuesta, self.url("cliente_suspender", self.cliente_id))
        self.assertNotContains(respuesta, "Reactivar cuenta")

    def test_cliente_suspendido_ofrece_reactivar_y_muestra_el_motivo(self):
        self.operador.post(self.url("cliente_suspender", self.cliente_id), {"motivo": "Fraude"})
        self.cliente_u.refresh_from_db()
        self.assertEqual(self.cliente_u.estado_id, ESTADO_SUSPENDIDO)
        respuesta = self.operador.get(self.url("cliente_detalle", self.cliente_id))
        self.assertContains(respuesta, "Reactivar cuenta")
        self.assertContains(respuesta, "Fraude")
        self.assertContains(respuesta, self.url("cliente_reactivar", self.cliente_id))

    def test_empleado_propio_no_ofrece_restablecer(self):
        respuesta = self.admin.get(self.url("empleado_detalle", self.admin_u.pk))
        self.assertContains(respuesta, "Es su propia cuenta")
        self.assertNotContains(respuesta, self.url("empleado_clave", self.admin_u.pk))

    def test_empleado_ajeno_ofrece_restablecer(self):
        respuesta = self.admin.get(self.url("empleado_detalle", self.operador_u.pk))
        self.assertContains(respuesta, self.url("empleado_clave", self.operador_u.pk))

    def test_resultado_de_clave_con_boton_de_copiar(self):
        respuesta = self.admin.post(self.url("empleado_clave", self.operador_u.pk))
        self.assertContains(respuesta, "Contraseña restablecida")
        self.assertContains(respuesta, "una sola vez")
        self.assertContains(respuesta, 'data-copiar="#clave-nueva"')
        self.assertContains(respuesta, 'id="clave-nueva"')

    def test_formulario_de_nuevo_empleado(self):
        respuesta = self.admin.get(self.url("empleado_nuevo"))
        self.assertContains(respuesta, "Crear empleado")
        self.assertContains(respuesta, "pagina-angosta")

    def test_auditoria_conserva_celdas_simples(self):
        self.operador.post(self.url("cliente_suspender", self.cliente_id), {"motivo": "Fraude"})
        respuesta = self.admin.get(self.url("auditoria"))
        self.assertContains(respuesta, "<td>Cliente suspendido</td>")
        self.assertContains(respuesta, "Fraude")


class LotesDisenoTests(Base):
    def test_resultado_tiene_descarga_y_script_en_su_bloque(self):
        respuesta = self.admin.post(
            self.url("lotes"), {"nombre": "Lote Z", "cantidad": 2, "serial_manual": "", "notas": ""}
        )
        self.assertContains(respuesta, "Guarda estos códigos ahora.")
        self.assertContains(respuesta, 'id="descargar-csv"')
        self.assertContains(respuesta, 'id="datos-csv"')
        self.assertContains(respuesta, "serial,codigo")
        self.assertContains(respuesta, "tarjetas-lote-z.csv")
        self.assertContains(respuesta, "no-imprimir")

    def test_lista_de_lotes_no_filtra_codigos(self):
        respuesta = self.admin.post(
            self.url("lotes"), {"nombre": "Lote Y", "cantidad": 2, "serial_manual": "", "notas": ""}
        )
        codigos = [codigo for _, codigo in respuesta.context["tarjetas"]]
        despues = self.admin.get(self.url("lotes"))
        self.assertContains(despues, "Lote Y")
        for codigo in codigos:
            self.assertNotContains(despues, codigo)
