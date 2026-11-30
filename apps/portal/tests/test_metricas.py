from datetime import date, datetime, timedelta, timezone as zona
from decimal import Decimal

from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga
from apps.control.tests.utiles import vehiculo_de_prueba
from apps.core import series
from apps.core.unidades import rendimiento_valor
from apps.portal.gestion import metricas as gestion_metricas
from apps.telemetria.models import Alerta, Sincronizacion
from apps.telemetria.selectors import metricas as selector_alertas
from apps.telemetria.tests.utiles import cliente_con_dispositivo, crear_alerta
from apps.usuarios.tests.utiles import BACKEND, crear_administrador, crear_cliente, crear_operador


def entrar(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend=BACKEND)
    return cliente


class SeriesTests(SimpleTestCase):
    def test_periodo_valido(self):
        self.assertEqual(series.periodo_valido("30", 90), 30)
        self.assertEqual(series.periodo_valido("365", 90), 365)
        self.assertEqual(series.periodo_valido("7", 90), 90)
        self.assertEqual(series.periodo_valido("abc", 30), 30)
        self.assertEqual(series.periodo_valido(None, 30), 30)

    def test_agrupacion_segun_el_periodo(self):
        self.assertEqual(series.agrupar_para(30), series.DIA)
        self.assertEqual(series.agrupar_para(90), series.SEMANA)
        self.assertEqual(series.agrupar_para(365), series.MES)

    def test_el_periodo_incluye_hoy(self):
        hoy = date(2026, 11, 29)
        self.assertEqual(series.desde_para(30, hoy), date(2026, 10, 31))
        self.assertEqual(len(series.cubetas(series.desde_para(30, hoy), hoy, series.DIA)), 30)

    def test_cubetas_por_semana_empiezan_en_lunes(self):
        lista = series.cubetas(date(2026, 11, 5), date(2026, 11, 29), series.SEMANA)
        self.assertEqual(lista, [date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16), date(2026, 11, 23)])

    def test_cubetas_por_mes_cruzan_el_anio(self):
        lista = series.cubetas(date(2026, 12, 5), date(2027, 2, 3), series.MES)
        self.assertEqual(lista, [date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)])

    def test_etiquetas(self):
        self.assertEqual(series.etiqueta_corta(date(2026, 11, 5), series.DIA), "5 nov")
        self.assertEqual(series.etiqueta_corta(date(2026, 11, 1), series.MES), "nov 26")
        self.assertEqual(series.etiqueta_larga(date(2026, 11, 23), series.SEMANA), "Semana del 23 nov 2026")
        self.assertEqual(series.etiqueta_larga(date(2026, 11, 1), series.MES), "nov 2026")

    def test_a_fecha_usa_la_zona_horaria_del_proyecto(self):
        # 03:00 UTC del 29 es todavía el 28 en El Salvador (UTC-6).
        self.assertEqual(series.a_fecha(datetime(2026, 11, 29, 3, 0, tzinfo=zona.utc)), date(2026, 11, 28))
        self.assertEqual(series.a_fecha(date(2026, 11, 29)), date(2026, 11, 29))

    def test_numero_texto(self):
        self.assertEqual(series.numero_texto(1234.5, 2, "$"), "$1 234.50")
        self.assertEqual(series.numero_texto(1234567.891, 1), "1 234 567.9")
        self.assertEqual(series.numero_texto(12.3, 1, sufijo="km/L"), "12.3 km/L")
        self.assertEqual(series.numero_texto(0), "0")

    def test_valores_por_cubeta_rellena_con_cero(self):
        fechas = [date(2026, 11, 1), date(2026, 11, 2)]
        self.assertEqual(series.valores_por_cubeta(fechas, {fechas[1]: {"total": 3}}, "total"), [0, 3])

    def test_grafica_arma_datos_y_tabla(self):
        g = series.grafica("g-x", "columnas", "T", ["a", "b"], [{"nombre": "S", "tono": "s1", "valores": [0, 2]}], prefijo="$")
        self.assertFalse(g["vacia"])
        self.assertEqual(g["id_datos"], "g-x-datos")
        self.assertEqual(g["datos"]["series"][0]["textos"], ["$0", "$2"])
        self.assertEqual(g["tabla"]["cabeceras"], ["Periodo", "S"])
        self.assertEqual(g["tabla"]["filas"], [["a", "$0"], ["b", "$2"]])

    def test_grafica_vacia(self):
        ceros = series.grafica("g", "columnas", "T", ["a"], [{"nombre": "S", "tono": "s1", "valores": [0]}])
        sin_datos = series.grafica("g", "linea", "T", [], [{"nombre": "S", "tono": "s1", "valores": []}])
        self.assertTrue(ceros["vacia"])
        self.assertTrue(sin_datos["vacia"])

    def test_grafica_rechaza_tonos_y_largos_incorrectos(self):
        with self.assertRaises(AssertionError):
            series.grafica("g", "linea", "T", ["a"], [{"nombre": "S", "tono": "rosa", "valores": [1]}])
        with self.assertRaises(AssertionError):
            series.grafica("g", "linea", "T", ["a", "b"], [{"nombre": "S", "tono": "s1", "valores": [1]}])

    def test_rendimiento_valor(self):
        self.assertEqual(rendimiento_valor(100, Decimal("10"), "KM", "L"), 10.0)
        self.assertIsNone(rendimiento_valor(100, Decimal("0"), "KM", "L"))
        self.assertAlmostEqual(rendimiento_valor(100, Decimal("10"), "MI", "GAL"), 23.52, places=1)

    def test_partes_de_dispositivos(self):
        partes = gestion_metricas.partes_de_dispositivos({"total": 4, "vinculados": 2, "disponibles": 1, "bloqueados": 1})
        self.assertEqual([p["pct"] for p in partes], [50.0, 25.0, 25.0])
        self.assertEqual(partes[0]["ancho"], "50.0")
        vacio = gestion_metricas.partes_de_dispositivos({"total": 0, "vinculados": 0, "disponibles": 0, "bloqueados": 0})
        self.assertEqual([p["pct"] for p in vacio], [0, 0, 0])


class SelectoresTests(TestCase):
    def setUp(self):
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.dispositivo = self.vehiculo.dispositivo

    def test_alertas_se_agrupan_por_dia_semana_y_mes_locales(self):
        crear_alerta(self.dispositivo, 1, severidad=2)
        crear_alerta(self.dispositivo, 2, severidad=1)
        hoy = timezone.localdate()
        inicio = series.inicio_de(hoy - timedelta(days=60))
        consulta = Alerta.objects.all()
        for agrupar in (series.DIA, series.SEMANA, series.MES):
            filas = selector_alertas.alertas_por_cubeta(consulta, inicio, agrupar)
            clave = series.cubeta_de(hoy, agrupar)
            self.assertEqual(list(filas), [clave], agrupar)
            self.assertEqual((filas[clave]["total"], filas[clave]["criticas"], filas[clave]["advertencias"]), (2, 1, 1))

    def test_alertas_por_tipo_de_mayor_a_menor(self):
        crear_alerta(self.dispositivo, 1, tipo="ect")
        crear_alerta(self.dispositivo, 2, tipo="volt")
        crear_alerta(self.dispositivo, 3, tipo="volt")
        tipos = selector_alertas.alertas_por_tipo(Alerta.objects.all(), series.inicio_de(timezone.localdate() - timedelta(days=5)))
        self.assertEqual(tipos, [("volt", 2), ("ect", 1)])

    def test_sincronizaciones_por_cubeta(self):
        Sincronizacion.objects.create(dispositivo=self.dispositivo, eventos_recibidos=1, eventos_nuevos=1)
        Sincronizacion.objects.create(dispositivo=self.dispositivo)
        hoy = timezone.localdate()
        filas = selector_alertas.sincronizaciones_por_cubeta(series.inicio_de(hoy - timedelta(days=3)), series.DIA)
        self.assertEqual(filas[hoy]["total"], 2)


class MetricasClienteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario, self.vehiculo = vehiculo_de_prueba()
        self.dispositivo = self.vehiculo.dispositivo
        self.c = entrar(self.usuario)
        self.url = reverse("customer:metricas", args=[self.vehiculo.pk])

    def _datos(self):
        hoy = timezone.localdate()
        ahora = timezone.now()
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2, ocurrida_en=ahora)
        crear_alerta(self.dispositivo, 2, tipo="ect", severidad=2, ocurrida_en=ahora)
        crear_alerta(self.dispositivo, 3, tipo="volt", severidad=1, ocurrida_en=ahora - timedelta(days=3))
        crear_alerta(self.dispositivo, 4, tipo="cab", severidad=1, ocurrida_en=ahora - timedelta(days=200))
        Recarga.objects.create(
            vehiculo=self.vehiculo, fecha=hoy - timedelta(days=10), kilometraje=1000, litros=Decimal("30"), costo=Decimal("40"), tanque_lleno=True
        )
        Recarga.objects.create(
            vehiculo=self.vehiculo, fecha=hoy - timedelta(days=2), kilometraje=1500, litros=Decimal("25"), costo=Decimal("50"), tanque_lleno=True
        )
        Mantenimiento.objects.create(
            vehiculo=self.vehiculo, tipo="aceite", fecha=hoy - timedelta(days=5), kilometraje=1200, costo=Decimal("120")
        )

    def test_exige_ser_el_dueno(self):
        self.assertEqual(Client().get(self.url).status_code, 302)
        otro = entrar(crear_cliente("otro@example.com"))
        self.assertEqual(otro.get(self.url).status_code, 404)
        self.assertEqual(entrar(crear_operador()).get(self.url).status_code, 403)

    def test_sin_datos_muestra_estados_vacios(self):
        respuesta = self.c.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Sin alertas en este periodo. ¡Buena señal!")
        self.assertContains(respuesta, "Registra al menos dos recargas con el tanque lleno")
        self.assertNotContains(respuesta, 'data-grafica="g-alertas-datos"')

    def test_periodo_por_defecto_y_validacion(self):
        self.assertEqual(self.c.get(self.url).context["dias"], 90)
        self.assertEqual(self.c.get(self.url, {"dias": "30"}).context["dias"], 30)
        self.assertEqual(self.c.get(self.url, {"dias": "365"}).context["dias"], 365)
        self.assertEqual(self.c.get(self.url, {"dias": "7"}).context["dias"], 90)
        self.assertEqual(self.c.get(self.url, {"dias": "x"}).status_code, 200)

    def test_cifras_del_periodo(self):
        self._datos()
        contexto = self.c.get(self.url).context
        self.assertEqual(contexto["kpi"]["alertas"], 3)  # la de hace 200 días queda fuera
        self.assertEqual(contexto["kpi"]["criticas"], 2)
        self.assertEqual(contexto["kpi"]["rendimiento"], "20.0 km/L")  # 500 km con 25 L
        self.assertEqual(contexto["kpi"]["gasto"], "$210.00")  # 40 + 50 de combustible y 120 de servicio
        anual = self.c.get(self.url, {"dias": "365"}).context
        self.assertEqual(anual["kpi"]["alertas"], 4)

    def test_series_de_las_graficas(self):
        self._datos()
        g = self.c.get(self.url).context["graficas"]
        por_serie = {s["nombre"]: sum(s["valores"]) for s in g["alertas"]["series"]}
        self.assertEqual(por_serie, {"Críticas": 2, "Advertencias": 1, "Informativas": 0})
        self.assertEqual(g["tipos"]["datos"]["etiquetas"], ["Temperatura del motor", "Voltaje de la batería"])
        self.assertEqual(g["tipos"]["series"][0]["valores"], [2.0, 1.0])
        self.assertEqual([round(v, 1) for v in g["rendimiento"]["series"][0]["valores"]], [20.0])
        gasto = {s["nombre"]: sum(s["valores"]) for s in g["gasto"]["series"]}
        self.assertEqual(gasto, {"Combustible": 90.0, "Servicios": 120.0})
        self.assertEqual(g["km"]["series"][0]["valores"], [1000.0, 1200.0, 1500.0])

    def test_pagina_con_datos_trae_graficas_tablas_y_scripts(self):
        self._datos()
        respuesta = self.c.get(self.url)
        for texto in (
            'data-grafica="g-alertas-datos"', 'id="g-alertas-datos"', 'data-grafica="g-gasto-datos"',
            "Ver los datos en una tabla", "js/graficas.js", "css/graficas.css", "Rendimiento promedio", "Control y mantenimiento",
        ):
            self.assertContains(respuesta, texto)

    def test_respeta_las_unidades_del_cliente(self):
        self._datos()
        cliente = self.usuario.cliente
        cliente.unidad_distancia = "MI"
        cliente.unidad_volumen = "GAL"
        cliente.save()
        contexto = self.c.get(self.url).context
        self.assertTrue(contexto["kpi"]["rendimiento"].endswith("mi/gal"))
        self.assertEqual(contexto["graficas"]["km"]["series"][0]["valores"][0], 621.0)  # 1000 km

    def test_enlaces_desde_el_panel_y_el_detalle(self):
        self.assertContains(self.c.get(reverse("customer:panel")), self.url)
        self.assertContains(self.c.get(reverse("customer:vehiculo_detalle", args=[self.vehiculo.pk])), self.url)


class MetricasGestionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = entrar(crear_administrador())
        self.operador = entrar(crear_operador())
        self.cliente_u, self.dispositivo, _ = cliente_con_dispositivo()
        self.url = reverse("gestion:metricas")

    def test_acceso(self):
        self.assertEqual(Client().get(self.url).status_code, 302)
        self.assertEqual(entrar(self.cliente_u).get(self.url).status_code, 403)
        self.assertEqual(self.operador.get(self.url).status_code, 200)
        self.assertEqual(self.admin.get(self.url).status_code, 200)

    def test_cifras_agregadas(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        crear_alerta(self.dispositivo, 2, tipo="volt", severidad=1)
        Sincronizacion.objects.create(dispositivo=self.dispositivo)
        kpi = self.operador.get(self.url).context["kpi"]
        self.assertEqual(kpi["clientes_nuevos"], 1)
        self.assertEqual(kpi["vinculaciones"], 1)
        self.assertEqual(kpi["sincronizaciones"], 1)
        self.assertEqual((kpi["alertas"], kpi["criticas"]), (2, 1))

    def test_el_operador_no_ve_datos_de_clientes(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        respuesta = self.operador.get(self.url)
        self.assertNotContains(respuesta, self.cliente_u.correo)
        self.assertNotContains(respuesta, self.dispositivo.serial)

    def test_pagina_trae_graficas_y_barra_de_dispositivos(self):
        crear_alerta(self.dispositivo, 1, tipo="ect", severidad=2)
        respuesta = self.operador.get(self.url)
        for texto in (
            'data-grafica="g-alertas-datos"', "Tipos de alerta más frecuentes", "Altas en la plataforma",
            "barra-segmentada", "Dispositivos por estado", "js/graficas.js",
        ):
            self.assertContains(respuesta, texto)

    def test_periodo_invalido_usa_30_dias(self):
        self.assertEqual(self.operador.get(self.url, {"dias": "5"}).context["dias"], 30)
        self.assertEqual(self.operador.get(self.url, {"dias": "90"}).context["dias"], 90)

    def test_enlaces_en_el_panel_y_el_menu(self):
        for c in (self.operador, self.admin):
            self.assertContains(c.get(reverse("gestion:panel")), f'href="{self.url}"')
