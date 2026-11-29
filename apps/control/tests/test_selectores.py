from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.control.models import Mantenimiento, Recarga, Recordatorio
from apps.control.selectors import control as selector
from apps.control.tests.utiles import vehiculo_de_prueba


class Base(TestCase):
    def setUp(self):
        _, self.vehiculo = vehiculo_de_prueba()
        self.hoy = timezone.localdate()

    def servicio(self, tipo="aceite", km=10000, dias_atras=0, costo=None):
        return Mantenimiento.objects.create(
            vehiculo=self.vehiculo, tipo=tipo, fecha=self.hoy - timedelta(days=dias_atras), kilometraje=km, costo=costo
        )

    def recarga(self, km, litros, lleno=True, dias_atras=0, costo=None):
        return Recarga.objects.create(
            vehiculo=self.vehiculo,
            fecha=self.hoy - timedelta(days=dias_atras),
            kilometraje=km,
            litros=Decimal(str(litros)),
            tanque_lleno=lleno,
            costo=costo,
        )

    def recordatorio(self, tipo="aceite", cada_km=5000, cada_dias=180, activo=True):
        return Recordatorio.objects.create(
            vehiculo=self.vehiculo, tipo=tipo, cada_km=cada_km, cada_dias=cada_dias, activo=activo
        )

    def estado(self, tipo="aceite"):
        return {e.recordatorio.tipo: e for e in selector.estados_recordatorios(self.vehiculo, self.hoy)}[tipo]


class KilometrajeTests(Base):
    def test_sin_datos_y_con_datos(self):
        self.assertIsNone(selector.kilometraje_actual(self.vehiculo))
        self.servicio(km=10000)
        self.recarga(12000, 30)
        self.assertEqual(selector.kilometraje_actual(self.vehiculo), 12000)

    def test_no_mezcla_vehiculos(self):
        _, otro = vehiculo_de_prueba("otro@example.com")
        Recarga.objects.create(vehiculo=otro, fecha=self.hoy, kilometraje=99999, litros=Decimal("10"))
        self.assertIsNone(selector.kilometraje_actual(self.vehiculo))

    def test_listas_filtran_por_vehiculo_y_tipo(self):
        self.servicio("aceite")
        self.servicio("frenos", km=11000)
        _, otro = vehiculo_de_prueba("otro@example.com")
        Mantenimiento.objects.create(vehiculo=otro, tipo="aceite", fecha=self.hoy, kilometraje=1)
        self.assertEqual(selector.mantenimientos_de(self.vehiculo).count(), 2)
        self.assertEqual(selector.mantenimientos_de(self.vehiculo, "frenos").count(), 1)
        self.assertEqual(selector.mantenimientos_de(self.vehiculo, "no-existe").count(), 2)


class EstadosTests(Base):
    def test_sin_recordatorios(self):
        self.assertEqual(selector.estados_recordatorios(self.vehiculo, self.hoy), [])

    def test_sin_servicio_registrado(self):
        self.recordatorio()
        self.assertEqual(self.estado().estado, "sin_registro")

    def test_al_dia(self):
        self.recordatorio()
        self.servicio(km=10000)
        e = self.estado()
        self.assertEqual((e.estado, e.restante_km, e.restante_dias, e.proximo_km), ("al_dia", 5000, 180, 15000))
        self.assertEqual(e.proximo_fecha, self.hoy + timedelta(days=180))

    def test_proximo_por_km(self):
        self.recordatorio()
        self.servicio(km=10000)
        self.recarga(14600, 30)  # faltan 400 km (el umbral es 500)
        self.assertEqual(self.estado().estado, "proximo")

    def test_vencido_por_km(self):
        self.recordatorio()
        self.servicio(km=10000)
        self.recarga(15200, 30)
        e = self.estado()
        self.assertEqual((e.estado, e.restante_km), ("vencido", -200))

    def test_proximo_y_vencido_por_fecha(self):
        self.recordatorio()
        self.servicio(km=10000, dias_atras=165)
        self.assertEqual(self.estado().estado, "proximo")
        Mantenimiento.objects.all().delete()
        self.servicio(km=10000, dias_atras=181)
        e = self.estado()
        self.assertEqual((e.estado, e.restante_dias), ("vencido", -1))

    def test_vence_hoy_no_esta_vencido_aun(self):
        self.recordatorio(cada_km=None)
        self.servicio(km=10000, dias_atras=180)
        e = self.estado()
        self.assertEqual((e.estado, e.restante_dias), ("proximo", 0))

    def test_solo_por_dias(self):
        self.recordatorio("bateria", cada_km=None, cada_dias=1095)
        self.servicio("bateria", km=10000, dias_atras=10)
        e = self.estado("bateria")
        self.assertEqual((e.estado, e.restante_km, e.proximo_km), ("al_dia", None, None))

    def test_pausado(self):
        self.recordatorio(activo=False)
        self.servicio(km=10000, dias_atras=999)
        self.assertEqual(self.estado().estado, "pausado")

    def test_cuenta_el_servicio_mas_reciente(self):
        self.recordatorio()
        self.servicio(km=1000, dias_atras=400)
        self.servicio(km=10000, dias_atras=10)
        self.assertEqual(self.estado().ultimo.kilometraje, 10000)

    def test_orden_de_lo_mas_urgente(self):
        self.recordatorio("aceite")
        self.recordatorio("frenos", cada_km=20000, cada_dias=None)
        self.recordatorio("bateria", cada_km=None, cada_dias=365)
        self.servicio("aceite", km=10000, dias_atras=1)
        self.servicio("frenos", km=1000, dias_atras=1)
        self.recarga(25000, 30)  # frenos vencidos (21000); aceite también (15000)
        self.servicio("bateria", km=20000, dias_atras=1)
        orden = [e.recordatorio.tipo for e in selector.estados_recordatorios(self.vehiculo, self.hoy)]
        self.assertEqual(set(orden[:2]), {"aceite", "frenos"})
        self.assertEqual(orden[2], "bateria")


class ConsumoTests(Base):
    def test_sin_datos(self):
        resumen = selector.consumo(self.vehiculo)
        self.assertEqual((resumen.tramos, resumen.ultimo, resumen.km_total), ([], None, 0))

    def test_un_tramo_entre_dos_llenados(self):
        self.recarga(1000, 40)
        self.recarga(1400, 38)
        resumen = selector.consumo(self.vehiculo)
        self.assertEqual(len(resumen.tramos), 1)
        tramo = resumen.ultimo
        self.assertEqual((tramo.km, tramo.litros), (400, Decimal("38.00")))  # los litros del primer llenado no cuentan

    def test_recargas_parciales_suman_al_tramo(self):
        self.recarga(1000, 40)
        self.recarga(1200, 15, lleno=False)
        self.recarga(1400, 25)
        tramo = selector.consumo(self.vehiculo).ultimo
        self.assertEqual((tramo.km, tramo.litros), (400, Decimal("40.00")))

    def test_parciales_antes_del_primer_llenado_se_ignoran(self):
        self.recarga(500, 10, lleno=False)
        self.recarga(1000, 40)
        self.recarga(1400, 40)
        self.assertEqual(selector.consumo(self.vehiculo).ultimo.litros, Decimal("40.00"))

    def test_varios_tramos_y_totales(self):
        for km, litros in ((1000, 40), (1400, 40), (1900, 50)):
            self.recarga(km, litros)
        resumen = selector.consumo(self.vehiculo)
        self.assertEqual([t.km for t in resumen.tramos], [400, 500])
        self.assertEqual((resumen.km_total, resumen.litros_total), (900, Decimal("90.00")))

    def test_mismo_kilometraje_no_hace_tramo(self):
        self.recarga(1000, 40)
        self.recarga(1000, 10)
        self.assertEqual(selector.consumo(self.vehiculo).tramos, [])

    def test_no_depende_del_orden_de_captura(self):
        self.recarga(1400, 40, dias_atras=0)
        self.recarga(1000, 40, dias_atras=10)
        self.assertEqual(len(selector.consumo(self.vehiculo).tramos), 1)


class GastosTests(Base):
    def test_suma_solo_el_ultimo_anio(self):
        self.servicio(costo=Decimal("50"), dias_atras=10)
        self.servicio(costo=Decimal("900"), dias_atras=400)
        self.recarga(1000, 30, costo=Decimal("30"), dias_atras=5)
        self.recarga(1400, 20, costo=None, dias_atras=2)
        g = selector.gastos(self.vehiculo, hoy=self.hoy)
        self.assertEqual((g["mantenimiento"], g["combustible"], g["total"]), (Decimal("50"), Decimal("30"), Decimal("80")))
        self.assertEqual(g["litros"], Decimal("50"))

    def test_sin_datos(self):
        g = selector.gastos(self.vehiculo, hoy=self.hoy)
        self.assertEqual((g["total"], g["litros"]), (Decimal("0"), Decimal("0")))
