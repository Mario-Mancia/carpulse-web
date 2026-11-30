from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.core import series
from apps.dispositivos.selectors.metricas import salud_de_flota
from apps.dispositivos.services.dispositivos import vincular_dispositivo
from apps.portal.customer import resumen
from apps.portal.customer.metricas import titular
from apps.portal.gestion import metricas as gestion_metricas
from apps.telemetria.selectors import alertas as selector_alertas
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta, tarjetas_nuevas
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador
from apps.vehiculos.models import Vehiculo

ESTATICOS = Path(settings.BASE_DIR) / "static"


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class DonaTests(SimpleTestCase):
    def test_trozos_con_porcentaje_y_tono_por_orden(self):
        g = series.dona("g-d", "Dona", [("A", 6), ("B", 3), ("C", 1)])
        self.assertEqual(g["tipo"], "dona")
        self.assertEqual([p["nombre"] for p in g["partes"]], ["A", "B", "C"])
        self.assertEqual([p["pct"] for p in g["partes"]], [60, 30, 10])
        self.assertEqual([p["tono"] for p in g["partes"]], ["s1", "s2", "s3"])
        self.assertEqual(g["datos"]["centro"], {"valor": "10", "texto": "alertas"})
        self.assertEqual(g["series"][0]["valores"], [6.0, 3.0, 1.0])

    def test_lo_que_sobra_se_junta_en_otras(self):
        g = series.dona("g-d", "Dona", [(f"T{i}", 10 - i) for i in range(8)])
        self.assertEqual(len(g["partes"]), series.MAXIMO_TROZOS_DONA + 1)
        self.assertEqual(g["partes"][-1]["nombre"], "Otras")
        self.assertEqual(g["partes"][-1]["tono"], "neutro")
        self.assertEqual(g["partes"][-1]["valor"], 5 + 4 + 3)

    def test_tono_indicado_se_respeta_aunque_haya_trozos_en_cero(self):
        g = series.dona("g-d", "Dona", [("A", 5, "s1"), ("B", 0, "s5"), ("C", 2, "s2")], unidad="dispositivos")
        self.assertEqual([(p["nombre"], p["tono"]) for p in g["partes"]], [("A", "s1"), ("C", "s2")])

    def test_tabla_con_porcentaje_y_vacia(self):
        g = series.dona("g-d", "Dona", [("A", 1), ("B", 1)])
        self.assertEqual(g["tabla"]["cabeceras"], ["Tipo", "Alertas", "Porcentaje"])
        self.assertEqual(g["tabla"]["filas"][0], ["A", "1", "50%"])
        self.assertTrue(series.dona("g-v", "Vacía", [])["vacia"])
        self.assertTrue(series.dona("g-v", "Vacía", [("A", 0)])["vacia"])

    def test_ayuda_solo_si_hay_texto(self):
        self.assertIsNone(series.ayuda())
        self.assertEqual(series.ayuda(para_ti="x"), {"que_ves": "", "como_leerlo": "", "para_ti": "x"})
        g = series.grafica("g-x", "linea", "T", ["a"], [{"nombre": "S", "tono": "s3", "valores": [1]}], ayuda=series.ayuda(para_ti="hola"))
        self.assertEqual(g["ayuda"]["para_ti"], "hola")

    def test_los_tonos_nuevos_existen_en_los_estilos(self):
        css = (ESTATICOS / "css" / "graficas.css").read_text(encoding="utf-8")
        for tono in ("s3", "s4", "s5"):
            self.assertIn(f".tono-{tono}", css)
            self.assertIn(f"--g-{tono}:", css)


class LogicaDelResumenTests(SimpleTestCase):
    def test_estado_critico(self):
        e = resumen.estado_general(2, 0, 0, 0, True)
        self.assertEqual(e["nivel"], "critico")
        self.assertIn("2 alertas críticas", e["texto"])

    def test_estado_aviso_por_advertencias_o_mantenimiento_vencido(self):
        self.assertEqual(resumen.estado_general(0, 1, 0, 0, True)["nivel"], "aviso")
        e = resumen.estado_general(0, 0, 2, 0, True)
        self.assertEqual(e["nivel"], "aviso")
        self.assertIn("2 mantenimientos vencidos", e["texto"])

    def test_estado_espera_si_nunca_sincronizo(self):
        self.assertEqual(resumen.estado_general(0, 0, 0, 0, False)["nivel"], "espera")

    def test_estado_ok_y_mantenimiento_cercano(self):
        self.assertEqual(resumen.estado_general(0, 0, 0, 0, True)["titulo"], "Todo en orden")
        self.assertIn("1 mantenimiento se acerca", resumen.estado_general(0, 0, 0, 1, True)["texto"])

    def test_ritmo_diario(self):
        hoy = timezone.localdate()
        self.assertIsNone(resumen.ritmo_diario([]))
        self.assertIsNone(resumen.ritmo_diario([(hoy, 100)]))
        self.assertIsNone(resumen.ritmo_diario([(hoy - timedelta(days=10), 100), (hoy, 500)]))  # menos de 14 días
        self.assertIsNone(resumen.ritmo_diario([(hoy - timedelta(days=30), 500), (hoy, 500)]))
        self.assertEqual(resumen.ritmo_diario([(hoy - timedelta(days=20), 1000), (hoy, 1400)]), 20.0)

    def test_titular_de_metricas(self):
        self.assertEqual(titular(0, 0, "90 días"), "En los últimos 90 días tu vehículo no tuvo alertas.")
        self.assertEqual(titular(3, 0, "30 días"), "En los últimos 30 días tu vehículo tuvo 3 alertas, ninguna crítica.")
        self.assertEqual(titular(1, 1, "30 días"), "En los últimos 30 días tu vehículo tuvo 1 alerta, 1 crítica.")


class ComparativasTests(SimpleTestCase):
    def test_sube_y_baja_segun_si_es_bueno(self):
        c = gestion_metricas.comparar(12, 10, sube_es_bueno=False)
        self.assertEqual((c["sentido"], c["cambio"], c["clase"]), ("sube", 20, "malo"))
        self.assertIn("20% más", c["texto"])
        c = gestion_metricas.comparar(5, 10, sube_es_bueno=False)
        self.assertEqual((c["sentido"], c["cambio"], c["clase"]), ("baja", -50, "bueno"))
        self.assertEqual(gestion_metricas.comparar(5, 10, sube_es_bueno=True)["clase"], "malo")

    def test_antes_en_cero_y_sin_movimiento(self):
        c = gestion_metricas.comparar(3, 0, sube_es_bueno=True)
        self.assertEqual((c["sentido"], c["cambio"], c["clase"]), ("nuevo", None, "bueno"))
        c = gestion_metricas.comparar(0, 0)
        self.assertEqual((c["sentido"], c["clase"]), ("igual", "neutro"))
        self.assertEqual(gestion_metricas.comparar(4, 4)["texto"], "igual que el periodo anterior")

    def test_un_cambio_diminuto_no_se_muestra_como_cero_por_ciento(self):
        self.assertEqual(gestion_metricas.comparar(1001, 1000)["cambio"], 1)

    def test_lectura_rapida(self):
        comp = {k: gestion_metricas.comparar(0, 0) for k in ("alertas", "criticas", "sincronizaciones", "clientes", "vinculaciones")}
        flota = {"total": 0, "inactivos": 0, "nunca": 0}
        soporte = {"sin_asignar": 0}
        self.assertEqual(gestion_metricas.lectura_rapida(comp, flota, soporte), ["Todavía no hay movimiento en este periodo."])
        comp["criticas"] = gestion_metricas.comparar(6, 4, sube_es_bueno=False)
        flota = {"total": 10, "inactivos": 2, "nunca": 1}
        frases = gestion_metricas.lectura_rapida(comp, flota, {"sin_asignar": 1})
        self.assertIn("Alertas críticas: 6 en este periodo, 50% más que el periodo anterior (antes: 4).", frases)
        self.assertIn("3 de 10 dispositivos vinculados llevan más de 7 días sin sincronizar o nunca lo han hecho: conviene revisarlos.", frases)
        self.assertIn("Hay 1 ticket de soporte sin responsable.", frases)


class SelectoresNuevosTests(TestCase):
    def setUp(self):
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.dispositivo = self.vehiculo.dispositivo

    def test_alertas_importantes_primero_las_graves_y_sin_informativas(self):
        ahora = timezone.now()
        crear_alerta(self.dispositivo, 1, tipo="volt", severidad=1, ocurrida_en=ahora)
        crear_alerta(self.dispositivo, 2, tipo="ect", severidad=2, ocurrida_en=ahora - timedelta(days=2))
        crear_alerta(self.dispositivo, 3, tipo="fuel", severidad=0, ocurrida_en=ahora)
        crear_alerta(self.dispositivo, 4, tipo="cab", severidad=2, ocurrida_en=ahora - timedelta(days=20))
        tipos = [a.tipo for a in selector_alertas.alertas_importantes(self.vehiculo, dias=7)]
        self.assertEqual(tipos, ["ect", "volt"])

    def test_ultimas_por_tipo_se_queda_con_la_mas_reciente(self):
        ahora = timezone.now()
        crear_alerta(self.dispositivo, 1, tipo="volt", severidad=1, valor_1=11.2, ocurrida_en=ahora - timedelta(days=3))
        crear_alerta(self.dispositivo, 2, tipo="volt", severidad=1, valor_1=12.1, ocurrida_en=ahora)
        crear_alerta(self.dispositivo, 3, tipo="ect", severidad=2, ocurrida_en=ahora)
        ultimas = selector_alertas.ultimas_por_tipo(self.vehiculo, ["volt", "fuel"])
        self.assertEqual(set(ultimas), {"volt"})
        self.assertEqual(ultimas["volt"].valor_1, 12.1)

    def test_salud_de_flota_separa_por_antiguedad(self):
        ahora = timezone.now()
        _, d1, _ = cliente_con_dispositivo("a@example.com")
        _, d2, _ = cliente_con_dispositivo("b@example.com")
        _, d3, _ = cliente_con_dispositivo("c@example.com")
        type(d1).objects.filter(pk=d1.pk).update(ultima_sincronizacion=ahora - timedelta(hours=2))
        type(d2).objects.filter(pk=d2.pk).update(ultima_sincronizacion=ahora - timedelta(days=3))
        type(d3).objects.filter(pk=d3.pk).update(ultima_sincronizacion=ahora - timedelta(days=10))
        flota = salud_de_flota(ahora)
        self.assertEqual((flota["total"], flota["activos"], flota["atrasados"], flota["inactivos"], flota["nunca"]), (4, 1, 1, 1, 1))


class ResumenDelVehiculoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.dispositivo = self.vehiculo.dispositivo
        self.c = entrar(self.usuario)
        self.url = reverse("customer:vehiculo_detalle", args=[self.vehiculo.pk])

    def _sincronizar(self):
        type(self.dispositivo).objects.filter(pk=self.dispositivo.pk).update(ultima_sincronizacion=timezone.now())

    def test_sin_sincronizar_invita_a_los_primeros_pasos(self):
        r = self.c.get(self.url)
        self.assertContains(r, "Esperando los primeros datos")
        self.assertContains(r, "Primeros pasos con tu tarjeta")
        self.assertContains(r, "Nada urgente por ahora")

    def test_todo_en_orden_cuando_ya_sincronizo_sin_alertas(self):
        self._sincronizar()
        r = self.c.get(self.url)
        self.assertContains(r, "Todo en orden")
        self.assertNotContains(r, "Primeros pasos con tu tarjeta")
        self.assertEqual(r.context["estado"]["nivel"], "ok")

    def test_alerta_critica_se_explica_con_que_significa_y_que_hacer(self):
        self._sincronizar()
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, valor_1=118.0)
        r = self.c.get(self.url)
        self.assertContains(r, "Necesita atención pronto")
        self.assertContains(r, "Qué significa")
        self.assertContains(r, "Qué puedes hacer")
        self.assertContains(r, "apaga el motor")
        self.assertContains(r, "Atiéndelo pronto")

    def test_una_alerta_repetida_sale_una_vez_con_cuantas_veces_paso(self):
        self._sincronizar()
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        crear_alerta(self.dispositivo, 2, tipo="ect", severidad=2)
        r = self.c.get(self.url)
        self.assertEqual(len(r.context["atencion"]), 1)
        self.assertContains(r, "Se repitió 2 veces")

    def test_las_alertas_viejas_o_informativas_no_piden_atencion(self):
        self._sincronizar()
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, ocurrida_en=timezone.now() - timedelta(days=12))
        crear_alerta(self.dispositivo, 2, tipo="fuel", severidad=0, valor_1=60.0)
        self.assertEqual(self.c.get(self.url).context["atencion"], [])

    def test_mantenimiento_vencido_aparece_en_lo_que_necesita_atencion(self):
        self._sincronizar()
        hoy = timezone.localdate()
        Mantenimiento.objects.create(vehiculo=self.vehiculo, tipo="aceite", fecha=hoy - timedelta(days=200), kilometraje=1000, costo=Decimal("50"))
        Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="aceite", cada_km=5000, cada_dias=180)
        r = self.c.get(self.url)
        self.assertContains(r, "Hay algo para revisar")
        self.assertContains(r, "ya toca")
        self.assertContains(r, reverse("customer:recordatorios", args=[self.vehiculo.pk]))

    def test_solo_se_muestran_pocas_y_se_ofrece_ver_todas(self):
        self._sincronizar()
        for n, tipo in enumerate(("ect", "volt", "ltft", "mil", "gas", "cab"), start=1):
            crear_alerta(self.dispositivo, n, tipo=tipo, severidad=1)
        r = self.c.get(self.url)
        self.assertEqual(len(r.context["atencion"]), resumen.MAXIMO_ATENCION)
        self.assertEqual(r.context["atencion_total"], 6)
        self.assertContains(r, "Ver todas las alertas")

    def test_lecturas_con_lo_ultimo_que_informo_el_dispositivo(self):
        crear_alerta(self.dispositivo, 1, tipo="volt", severidad=1, valor_1=11.4)
        Vehiculo.objects.filter(pk=self.vehiculo.pk).update(odometro_km=152340, odometro_en=timezone.now())
        r = self.c.get(self.url)
        self.assertContains(r, "11.4 V")
        self.assertContains(r, "152 340 km")
        self.assertContains(r, "Lo informó tu tarjeta")
        self.assertContains(r, "no transmite en vivo")

    def test_lecturas_sin_kilometraje_ni_alertas(self):
        lecturas = self.c.get(self.url).context["lecturas"]
        self.assertEqual([l["nombre"] for l in lecturas], ["Kilometraje"])
        self.assertEqual(lecturas[0]["valor"], "Sin dato")

    def test_estimaciones_sin_datos_dicen_que_hace_falta(self):
        estimaciones = self.c.get(self.url).context["estimaciones"]
        self.assertEqual(len(estimaciones), 4)
        self.assertTrue(estimaciones[0]["pendiente"])
        self.assertContains(self.c.get(self.url), "Aún no se puede estimar")
        self.assertContains(self.c.get(self.url), "no sustituyen una revisión mecánica")

    def test_estimacion_del_ritmo_y_del_proximo_mantenimiento(self):
        hoy = timezone.localdate()
        Mantenimiento.objects.create(vehiculo=self.vehiculo, tipo="aceite", fecha=hoy - timedelta(days=30), kilometraje=1000, costo=Decimal("50"))
        Recarga.objects.create(vehiculo=self.vehiculo, fecha=hoy - timedelta(days=1), kilometraje=2000, litros=Decimal("30"), costo=Decimal("40"), tanque_lleno=True)
        Recordatorio.objects.create(vehiculo=self.vehiculo, tipo="aceite", cada_km=5000)
        r = self.c.get(self.url)
        self.assertContains(r, "Unos 34 km al día")
        self.assertContains(r, "tocaría hacia el")
        self.assertContains(r, "Cambio de aceite y filtro")

    def test_estimacion_de_la_tendencia_de_alertas(self):
        ahora = timezone.now()
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, ocurrida_en=ahora - timedelta(days=40))
        crear_alerta(self.dispositivo, 2, tipo="volt", severidad=1, ocurrida_en=ahora - timedelta(days=45))
        crear_alerta(self.dispositivo, 3, tipo="cab", severidad=1, ocurrida_en=ahora - timedelta(days=3))
        item = self.c.get(self.url).context["estimaciones"][2]
        self.assertEqual(item["valor"], "Va mejorando")
        self.assertIn("1 alerta importante en los últimos 30 días, frente a 2", item["texto"])

    def test_estimacion_del_rendimiento_compara_con_el_promedio(self):
        hoy = timezone.localdate()
        km, fecha = 1000, hoy - timedelta(days=60)
        Recarga.objects.create(vehiculo=self.vehiculo, fecha=fecha, kilometraje=km, litros=Decimal("30"), costo=Decimal("30"), tanque_lleno=True)
        for litros in ("30", "30", "30", "50"):  # los tres primeros rinden 10 km/L y el último, 6
            km += 300 if litros == "30" else 300
            fecha += timedelta(days=10)
            Recarga.objects.create(vehiculo=self.vehiculo, fecha=fecha, kilometraje=km, litros=Decimal(litros), costo=Decimal("30"), tanque_lleno=True)
        item = self.c.get(self.url).context["estimaciones"][3]
        self.assertEqual(item["valor"], "Gastaste más de lo habitual")
        self.assertEqual(item["nivel"], "aviso")

    def test_dona_y_columnas_de_los_ultimos_30_dias(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        r = self.c.get(self.url)
        self.assertEqual(r.context["graficas"]["tipos"]["tipo"], "dona")
        self.assertContains(r, 'data-grafica="g-tipos-datos"')
        self.assertContains(r, 'data-grafica="g-alertas-datos"')
        self.assertContains(r, "js/graficas.js")
        self.assertContains(r, "Lo más movido fue")  # explicación de las columnas

    def test_conserva_ficha_alertas_recientes_y_enlaces(self):
        r = self.c.get(self.url)
        for texto in ("Ficha del vehículo", "Datos del vehículo", "Monitores de emisiones", "Sin alertas. Todo en orden."):
            self.assertContains(r, texto)
        self.assertContains(r, reverse("customer:vehiculo_editar", args=[self.vehiculo.pk]))

    def test_no_se_ve_el_resumen_de_otro_cliente(self):
        otro, _ = vehiculo_de_prueba("otro@example.com")
        self.assertEqual(entrar(otro).get(self.url).status_code, 404)


class MetricasExplicadasTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.dispositivo = self.vehiculo.dispositivo
        self.c = entrar(self.usuario)
        self.url = reverse("customer:metricas", args=[self.vehiculo.pk])

    def test_cada_grafica_explica_que_se_ve_como_leerla_y_que_significa(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        crear_alerta(self.dispositivo, 2, tipo="volt", severidad=1)
        r = self.c.get(self.url)
        self.assertContains(r, "Qué estás viendo", count=5)
        self.assertContains(r, "Cómo leerlo", count=5)
        self.assertContains(r, "Qué significa para ti", count=5)
        for g in r.context["graficas"].values():
            self.assertTrue(g["ayuda"]["para_ti"])

    def test_la_dona_dice_cual_es_la_alerta_mas_frecuente(self):
        for n in (1, 2):
            crear_alerta(self.dispositivo, n, tipo="ect", severidad=2)
        crear_alerta(self.dispositivo, 3, tipo="volt", severidad=1)
        g = self.c.get(self.url).context["graficas"]["tipos"]
        self.assertEqual(g["tipo"], "dona")
        self.assertIn("«Temperatura del motor»: 2 veces de 3 (67%)", g["ayuda"]["para_ti"])

    def test_titular_con_el_resumen_del_periodo(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        crear_alerta(self.dispositivo, 2, tipo="volt", severidad=1)
        r = self.c.get(self.url)
        self.assertContains(r, "En los últimos 90 días tu vehículo tuvo 2 alertas, 1 crítica.")

    def test_sin_datos_conserva_los_mensajes_vacios_y_explica(self):
        r = self.c.get(self.url)
        self.assertContains(r, "Sin alertas en este periodo. ¡Buena señal!")
        self.assertContains(r, "no hubo alertas")

    def test_la_dona_lista_cada_parte_con_su_porcentaje(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        r = self.c.get(self.url)
        self.assertContains(r, "dona-lista")
        self.assertContains(r, "100%")


class AccesosDelVehiculoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.c = entrar(self.usuario)

    def _url(self, nombre, *extra):
        return reverse(f"customer:{nombre}", args=[self.vehiculo.pk, *extra])

    def test_todas_las_areas_del_vehiculo_estan_a_un_clic(self):
        r = self.c.get(self._url("vehiculo_detalle"))
        self.assertContains(r, "subnav-vehiculo")
        for nombre in ("vehiculo_detalle", "metricas", "vehiculo_alertas", "control", "mantenimientos", "recargas", "recordatorios", "vehiculo_editar"):
            self.assertContains(r, f'href="{self._url(nombre)}"')

    def test_marca_la_seccion_actual_en_cada_pantalla(self):
        casos = {
            "vehiculo_detalle": "Resumen", "metricas": "Métricas", "vehiculo_alertas": "Alertas", "control": "Control",
            "mantenimientos": "Servicios", "mantenimiento_nuevo": "Servicios", "recargas": "Combustible",
            "recarga_nueva": "Combustible", "recordatorios": "Recordatorios", "recordatorio_nuevo": "Recordatorios",
            "vehiculo_editar": "Datos",
        }
        for nombre, texto in casos.items():
            r = self.c.get(self._url(nombre))
            self.assertEqual(r.status_code, 200, nombre)
            self.assertContains(r, 'class="subnav-enlace activo"', count=1, msg_prefix=nombre)
            self.assertContains(r, f'aria-current="page"><span class="material-symbols-rounded" aria-hidden="true">', msg_prefix=nombre)
            self.assertRegex(r.content.decode(), r'subnav-enlace activo"[^>]*>(?:<span[^>]*>[^<]*</span>)' + texto + "</a>")

    def test_no_aparece_fuera_de_las_pantallas_del_vehiculo(self):
        for nombre in ("customer:panel", "customer:ajustes", "customer:soporte", "customer:agregar_dispositivo"):
            self.assertNotContains(self.c.get(reverse(nombre)), "subnav-vehiculo", msg_prefix=nombre)

    def test_no_aparece_en_gestion_ni_en_el_inicio(self):
        self.assertNotContains(entrar(crear_operador()).get(reverse("gestion:panel")), "subnav-vehiculo")
        self.assertNotContains(self.client.get(reverse("guest:inicio")), "subnav-vehiculo")

    def test_con_un_solo_vehiculo_no_hay_selector(self):
        r = self.c.get(self._url("vehiculo_detalle"))
        self.assertContains(r, "subnav-vehiculo-nombre")
        self.assertNotContains(r, "Cambiar de vehículo")

    def test_con_varios_vehiculos_permite_cambiar_conservando_la_seccion(self):
        serial, codigo = tarjetas_nuevas(1)[0]
        nuevo = vincular_dispositivo(serial=serial, codigo=codigo, cliente=self.usuario.cliente).vehiculo
        Vehiculo.objects.filter(pk=nuevo.pk).update(alias="Camioneta")
        r = self.c.get(self._url("metricas"))
        self.assertContains(r, "Cambiar de vehículo")
        self.assertContains(r, "Camioneta")
        self.assertContains(r, f'href="{reverse("customer:metricas", args=[nuevo.pk])}"')

    def test_el_selector_no_ofrece_vehiculos_de_otros_clientes(self):
        otro, vehiculo_otro = vehiculo_de_prueba("otro@example.com")
        Vehiculo.objects.filter(pk=vehiculo_otro.pk).update(alias="Ajeno")
        self.assertNotContains(self.c.get(self._url("vehiculo_detalle")), "Ajeno")


class BarraYTextoGrandeTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_soporte_vive_en_el_menu_de_la_cuenta_y_no_en_la_barra(self):
        r = entrar(crear_cliente()).get(reverse("customer:panel"))
        self.assertContains(r, f'href="{reverse("customer:soporte")}"')
        self.assertContains(r, "support_agent", count=1)
        self.assertContains(r, 'class="dropdown-item "')

    def test_soporte_se_marca_activo_en_el_menu(self):
        r = entrar(crear_cliente()).get(reverse("customer:soporte"))
        self.assertContains(r, 'class="dropdown-item active"')

    def test_el_equipo_no_ve_el_soporte_del_cliente_en_el_menu(self):
        r = entrar(crear_operador()).get(reverse("gestion:panel"))
        self.assertNotContains(r, reverse("customer:soporte"))

    def test_boton_de_texto_grande_para_clientes_e_invitados_pero_no_para_gestion(self):
        self.assertContains(entrar(crear_cliente()).get(reverse("customer:panel")), "data-alternar-texto")
        self.assertContains(self.client.get(reverse("guest:inicio")), "data-alternar-texto")
        self.assertNotContains(entrar(crear_operador()).get(reverse("gestion:panel")), "data-alternar-texto")

    def test_el_texto_grande_se_aplica_antes_de_pintar(self):
        r = self.client.get(reverse("guest:inicio"))
        self.assertContains(r, 'localStorage.getItem("texto")')
        self.assertContains(r, "css/ux.css")
        self.assertContains(r, "js/ux.js")

    def test_ajustes_tiene_el_interruptor(self):
        r = entrar(crear_cliente()).get(reverse("customer:ajustes"))
        self.assertContains(r, "data-interruptor-texto")
        self.assertContains(r, "Tamaño del texto")

    def test_los_archivos_del_texto_grande(self):
        js = (ESTATICOS / "js" / "ux.js").read_text(encoding="utf-8")
        self.assertIn('var CLAVE = "texto";', js)
        self.assertIn("window.print()", js)
        css = (ESTATICOS / "css" / "ux.css").read_text(encoding="utf-8")
        self.assertIn('html[data-texto="grande"]', css)

    def test_las_graficas_se_redibujan_al_cambiar_el_texto(self):
        js = (ESTATICOS / "js" / "graficas.js").read_text(encoding="utf-8")
        self.assertIn("texto:cambio", js)
        self.assertIn("dona: dona", js)

    def test_la_hoja_de_impresion_oculta_la_navegacion_y_fuerza_colores_claros(self):
        css = (ESTATICOS / "css" / "ux.css").read_text(encoding="utf-8")
        parte = css[css.index("@media print"):]
        for texto in (".barra-superior", ".subnav-vehiculo", 'html[data-bs-theme="dark"]', "print-color-adjust"):
            self.assertIn(texto, parte)


class PanelYBienvenidaTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_cliente_nuevo_ve_como_empezar(self):
        r = entrar(crear_cliente()).get(reverse("customer:panel"))
        self.assertContains(r, "Todavía no tienes dispositivos vinculados.")
        self.assertContains(r, "Ten a la mano tu tarjeta")
        self.assertContains(r, reverse("customer:agregar_dispositivo"))

    def test_tarjeta_sin_sincronizar_dice_que_espera_datos(self):
        usuario, _ = vehiculo_de_prueba()
        self.assertContains(entrar(usuario).get(reverse("customer:panel")), "Esperando los primeros datos")

    def test_tarjeta_sincronizada_sin_alertas_dice_todo_en_orden(self):
        usuario, vehiculo = vehiculo_de_prueba()
        type(vehiculo.dispositivo).objects.filter(pk=vehiculo.dispositivo.pk).update(ultima_sincronizacion=timezone.now())
        r = entrar(usuario).get(reverse("customer:panel"))
        self.assertContains(r, "Todo en orden.")
        self.assertContains(r, "frase-ok")

    def test_alertas_criticas_se_dicen_en_palabras_claras(self):
        usuario, vehiculo = vehiculo_de_prueba()
        crear_alerta(vehiculo.dispositivo, 1, tipo="ect", severidad=2)
        crear_alerta(vehiculo.dispositivo, 2, tipo="volt", severidad=2)
        r = entrar(usuario).get(reverse("customer:panel"))
        self.assertContains(r, "Necesita atención.")
        self.assertContains(r, "2 alertas críticas en los últimos 7 días")

    def test_el_boton_principal_lleva_al_resumen(self):
        usuario, vehiculo = vehiculo_de_prueba()
        r = entrar(usuario).get(reverse("customer:panel"))
        self.assertContains(r, "Ver mi vehículo")
        self.assertContains(r, reverse("customer:vehiculo_detalle", args=[vehiculo.pk]))


class InicioPublicoTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_muestra_un_panel_de_ejemplo_claramente_marcado(self):
        r = self.client.get(reverse("guest:inicio"))
        for texto in ("Así se ve tu panel", "Ejemplo ilustrativo", "Qué significa", "Qué puedes hacer", "dona-css"):
            self.assertContains(r, texto)

    def test_explica_los_tres_pasos_y_el_texto_grande(self):
        r = self.client.get(reverse("guest:inicio"))
        self.assertContains(r, "Empieza en tres pasos")
        self.assertContains(r, "Texto grande")

    def test_el_ejemplo_no_invita_a_ir_al_panel_sin_sesion(self):
        r = self.client.get(reverse("guest:inicio"))
        self.assertNotContains(r, "Ir a mi panel")
        self.assertContains(r, "necesitas la tarjeta")

    def test_carga_los_colores_de_las_graficas(self):
        self.assertContains(self.client.get(reverse("guest:inicio")), "css/graficas.css")

    def test_las_demas_paginas_publicas_siguen_funcionando(self):
        for nombre in ("guest:manual", "guest:contacto", "guest:terminos"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)


class MetricasDeGestionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.operador = entrar(crear_operador())
        self.cliente_u, self.dispositivo, _ = cliente_con_dispositivo()
        self.url = reverse("gestion:metricas")

    def test_compara_con_el_periodo_anterior(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        crear_alerta(self.dispositivo, 2, tipo="volt", severidad=1, ocurrida_en=timezone.now() - timedelta(days=40))
        contexto = self.operador.get(self.url).context
        alertas, criticas = contexto["comparativas"]["alertas"], contexto["comparativas"]["criticas"]
        self.assertEqual((alertas["actual"], alertas["previo"], alertas["sentido"], alertas["clase"]), (1, 1, "igual", "neutro"))
        self.assertEqual((criticas["actual"], criticas["previo"], criticas["sentido"], criticas["clase"]), (1, 0, "nuevo", "malo"))

    def test_cuatro_tarjetas_con_su_comparativa(self):
        r = self.operador.get(self.url)
        self.assertEqual([t["etiqueta"] for t in r.context["tarjetas"]], ["Clientes nuevos", "Dispositivos vinculados", "Sincronizaciones", "Alertas críticas"])
        self.assertContains(r, "delta delta-")

    def test_lectura_rapida_avisa_de_dispositivos_sin_sincronizar(self):
        r = self.operador.get(self.url)
        self.assertEqual(r.context["flota"]["nunca"], 1)
        self.assertContains(r, "Lo más importante del periodo")
        self.assertContains(r, "sin sincronizar o nunca lo han hecho")

    def test_dona_de_salud_de_dispositivos_y_dona_de_tipos(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        r = self.operador.get(self.url)
        self.assertEqual(r.context["graficas"]["flota"]["tipo"], "dona")
        self.assertEqual(r.context["graficas"]["tipos"]["tipo"], "dona")
        self.assertContains(r, 'data-grafica="g-flota-datos"')
        self.assertContains(r, "Nunca se han sincronizado")

    def test_seccion_de_soporte_con_cifras(self):
        r = self.operador.get(self.url)
        for clave in ("sin_asignar", "abiertos", "en_proceso", "esperando", "promedio", "satisfechos"):
            self.assertIn(clave, r.context["soporte"])
        self.assertContains(r, "Sin responsable")
        self.assertContains(r, reverse("gestion:tickets"))

    def test_exportar_pdf_y_encabezado_de_impresion(self):
        r = self.operador.get(self.url)
        self.assertContains(r, "Exportar PDF")
        self.assertContains(r, "data-imprimir")
        self.assertContains(r, "solo-impresion")
        self.assertContains(r, "Informe de métricas")

    def test_sigue_sin_mostrar_datos_de_clientes(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        r = self.operador.get(self.url)
        self.assertNotContains(r, self.cliente_u.correo)
        self.assertNotContains(r, self.dispositivo.serial)

    def test_administrador_tambien_entra(self):
        self.assertEqual(entrar(crear_administrador()).get(self.url).status_code, 200)

    def test_cliente_no_entra(self):
        self.assertEqual(entrar(self.cliente_u).get(self.url).status_code, 403)
