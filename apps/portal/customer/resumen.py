"""Resumen del vehículo para el cliente (Fase 9.5).

Lo que el dispositivo puede informar es poco (alertas, kilometraje y datos del vehículo), así que aquí no se inventa
nada: el estado general sale de las alertas y los mantenimientos; las "lecturas" son lo último que avisó el dispositivo;
y las "estimaciones" son cuentas sencillas y explicables sobre los registros de la persona (no son inteligencia artificial).
"""
import math
from datetime import timedelta

from django.utils import timezone

from apps.control.presentacion import anotar_estados
from apps.control.selectors import control as selector_control
from apps.control.selectors import metricas as selector_control_metricas
from apps.core.series import DIA, desde_para, etiqueta_larga, inicio_de
from apps.core.unidades import texto_consumo, texto_distancia
from apps.portal.customer import graficas
from apps.telemetria.explicaciones import Explicacion, explicar
from apps.telemetria.presentacion import SEVERIDAD_CLASE, anotar
from apps.telemetria.selectors import alertas as selector_alertas
from apps.telemetria.selectors import metricas as selector_metricas
from apps.telemetria.models import Alerta

DIAS_ATENCION = 7
DIAS_GRAFICAS = 30
MAXIMO_ATENCION = 4
MINIMO_DIAS_RITMO = 14
VENTANA_RITMO_DIAS = 120
MINIMO_TRAMOS_COMPARAR = 3
UMBRAL_RENDIMIENTO = 10  # % de diferencia con el promedio para avisar

AVISO_ESTIMACIONES = (
    "Son cuentas sencillas hechas con tus propios registros y con lo que informa tu dispositivo. "
    "Sirven de guía; no sustituyen una revisión mecánica."
)
AVISO_LECTURAS = (
    "Tu dispositivo no transmite en vivo: avisa cuando algo cambia o se sale de lo normal. "
    "Por eso aquí ves lo último que informó, con su fecha."
)

ESTADO_DE_LECTURA = {2: "Crítico", 1: "Con aviso", 0: "Informativo"}
LECTURAS = (
    ("ect", "Temperatura del motor", "thermostat", lambda a: f"{a.valor_1:.0f} °C"),
    ("volt", "Batería", "battery_charging_full", lambda a: f"{a.valor_1:.1f} V"),
    ("fuel", "Combustible", "local_gas_station", lambda a: f"{a.valor_1:.0f} % del tanque"),
    ("ltft", "Mezcla de combustible", "tune", lambda a: f"{a.valor_1:+.1f} %"),
    ("cab", "Temperatura en la cabina", "device_thermostat", lambda a: f"{a.valor_1:.1f} °C"),
)


def _plural(cantidad, singular, plural):
    return f"{cantidad} {singular if cantidad == 1 else plural}"


def _estado(nivel, icono, titulo, texto):
    return {"nivel": nivel, "icono": icono, "titulo": titulo, "texto": texto}


def estado_general(criticas, advertencias, vencidos, proximos, sincronizo):
    """El "semáforo" del vehículo: nivel (critico, aviso, espera u ok), icono, título y una frase."""
    if criticas:
        return _estado(
            "critico",
            "report",
            "Necesita atención pronto",
            f"Hubo {_plural(criticas, 'alerta crítica', 'alertas críticas')} en los últimos {DIAS_ATENCION} días. "
            "Más abajo te explicamos qué significa y qué puedes hacer.",
        )
    if advertencias or vencidos:
        partes = []
        if advertencias:
            partes.append(_plural(advertencias, "advertencia", "advertencias"))
        if vencidos:
            partes.append(_plural(vencidos, "mantenimiento vencido", "mantenimientos vencidos"))
        return _estado(
            "aviso",
            "warning",
            "Hay algo para revisar",
            f"Tienes {' y '.join(partes)}. No es una emergencia, pero conviene atenderlo.",
        )
    if not sincronizo:
        return _estado(
            "espera",
            "hourglass_top",
            "Esperando los primeros datos",
            "Cuando tu tarjeta se conecte a internet, aquí verás cómo va tu vehículo.",
        )
    texto = f"No hubo alertas en los últimos {DIAS_ATENCION} días."
    if proximos:
        texto += f" {_plural(proximos, 'mantenimiento se acerca', 'mantenimientos se acercan')}."
    return _estado("ok", "check_circle", "Todo en orden", texto)


# ---------- Qué necesita atención ----------

def _item_de_alerta(alerta):
    return {
        "clase": alerta.clase,
        "icono": "error" if alerta.severidad >= 2 else "warning",
        "titulo": alerta.texto.titulo,
        "detalle": alerta.texto.detalle,
        "cuando": alerta.ocurrida_en,
        "aproximada": not alerta.hora_exacta,
        "veces": 1,
        "explicacion": explicar(alerta.tipo, alerta.severidad),
        "mantenimiento": False,
    }


def _item_de_mantenimiento(estado):
    vencido = estado.estado == "vencido"
    if vencido:
        explicacion = Explicacion(
            "Ya se cumplió el intervalo que programaste para este servicio.",
            "Agenda el servicio y regístralo en Servicios para que el recordatorio vuelva a contar.",
            "Atiéndelo pronto",
            "alta",
        )
    else:
        explicacion = Explicacion(
            "Se está acercando el intervalo que programaste para este servicio.",
            "Ve buscando fecha en el taller; así no se te pasa.",
            "Conviene revisarlo",
            "media",
        )
    return {
        "clase": "danger" if vencido else "warning",
        "icono": "build",
        "titulo": f"{estado.recordatorio.get_tipo_display()}: {'ya toca' if vencido else 'se acerca'}",
        "detalle": estado.detalle,
        "cuando": None,
        "aproximada": False,
        "veces": 1,
        "explicacion": explicacion,
        "mantenimiento": True,
    }


def atencion(alertas, estados, unidad_distancia):
    """(items, total): lo que la persona debería revisar, lo más urgente primero.

    Una alerta que se repite sale una sola vez (con cuántas veces pasó). Se muestran pocas para no abrumar.
    """
    items, por_tipo = [], {}
    for alerta in anotar(alertas, unidad_distancia):
        if alerta.tipo in por_tipo:
            por_tipo[alerta.tipo]["veces"] += 1
            continue
        item = _item_de_alerta(alerta)
        por_tipo[alerta.tipo] = item
        items.append(item)
    items += [_item_de_mantenimiento(e) for e in estados if e.estado in ("vencido", "proximo")]
    items.sort(key=lambda i: 0 if i["clase"] == "danger" else 1)
    return items[:MAXIMO_ATENCION], len(items)


# ---------- Lecturas ----------

def lecturas(vehiculo, cliente, ahora=None):
    """Lo último que se sabe del vehículo: kilometraje y la última lectura que avisó cada sensor."""
    resultado = []
    km = selector_control.kilometraje(vehiculo, ahora)
    if km.km is not None:
        resultado.append(
            {
                "icono": "speed",
                "nombre": "Kilometraje",
                "valor": texto_distancia(km.km, cliente.unidad_distancia),
                "nota": "Lo informó tu tarjeta"
                if km.origen == selector_control.ORIGEN_DISPOSITIVO
                else "Lo anotaste tú en tus registros",
                "cuando": km.actualizado_en,
                "estado": "",
                "clase": "",
            }
        )
    else:
        resultado.append(
            {
                "icono": "speed",
                "nombre": "Kilometraje",
                "valor": "Sin dato",
                "nota": "Anótalo en Servicios o en Combustible y lo usaremos.",
                "cuando": None,
                "estado": "",
                "clase": "",
            }
        )
    ultimas = selector_alertas.ultimas_por_tipo(vehiculo, [tipo for tipo, *_ in LECTURAS])
    for tipo, nombre, icono, formato in LECTURAS:
        alerta = ultimas.get(tipo)
        if alerta is None or alerta.valor_1 is None:
            continue
        resultado.append(
            {
                "icono": icono,
                "nombre": nombre,
                "valor": formato(alerta),
                "nota": "",
                "cuando": alerta.ocurrida_en,
                "aproximada": not alerta.hora_exacta,
                "estado": ESTADO_DE_LECTURA.get(alerta.severidad, ""),
                "clase": SEVERIDAD_CLASE.get(alerta.severidad, "secondary"),
            }
        )
    return resultado


# ---------- Estimaciones ----------

def ritmo_diario(puntos):
    """Kilómetros por día a partir de [(fecha, km)]: pide al menos 14 días entre el primer y el último registro."""
    if len(puntos) < 2:
        return None
    dias = (puntos[-1][0] - puntos[0][0]).days
    km = puntos[-1][1] - puntos[0][1]
    if dias < MINIMO_DIAS_RITMO or km <= 0:
        return None
    return km / dias


def _pendiente(icono, titulo, texto):
    return {"icono": icono, "titulo": titulo, "valor": "Aún no se puede estimar", "texto": texto, "base": "", "nivel": "neutro", "pendiente": True}


def estimar_ritmo(puntos, unidad):
    ritmo = ritmo_diario(puntos)
    if ritmo is None:
        return None, _pendiente(
            "route",
            "Cuánto recorres",
            f"Necesito al menos dos registros de kilometraje con {MINIMO_DIAS_RITMO} días entre ellos. "
            "Se van juntando solos cuando anotas servicios o recargas.",
        )
    return ritmo, {
        "icono": "route",
        "titulo": "Cuánto recorres",
        "valor": f"Unos {texto_distancia(round(ritmo), unidad)} al día",
        "texto": f"Al mes serían unos {texto_distancia(round(ritmo * 30), unidad)}.",
        "base": f"Calculado con {len(puntos)} registros, del {puntos[0][0]:%d/%m/%Y} al {puntos[-1][0]:%d/%m/%Y}.",
        "nivel": "neutro",
        "pendiente": False,
    }


def estimar_servicio(estados, ritmo, hoy, unidad):
    """Cuándo tocaría el mantenimiento más cercano que ya está programado."""
    if not estados:
        return _pendiente(
            "event_upcoming",
            "Próximo mantenimiento",
            "Programa recordatorios en Recordatorios y te diremos cuándo toca cada servicio.",
        )
    candidatos, solo_km = [], []
    for e in estados:
        if e.estado not in ("al_dia", "proximo"):
            continue
        dias = e.restante_dias
        if e.restante_km is not None:
            if ritmo:
                por_km = max(0, math.ceil(e.restante_km / ritmo))
                dias = por_km if dias is None else min(dias, por_km)
            elif dias is None:
                solo_km.append(e)
        if dias is not None:
            candidatos.append((dias, e))
    if candidatos:
        dias, e = min(candidatos, key=lambda c: c[0])
        fecha = hoy + timedelta(days=max(dias, 0))
        return {
            "icono": "event_upcoming",
            "titulo": "Próximo mantenimiento",
            "valor": e.recordatorio.get_tipo_display(),
            "texto": f"Con tu ritmo actual tocaría hacia el {etiqueta_larga(fecha, DIA)}"
            + (" (muy pronto)." if dias < 7 else f" (en unos {dias} días)."),
            "base": "Sale de tus recordatorios y de lo que recorres al día.",
            "nivel": "aviso" if e.estado == "proximo" else "ok",
            "pendiente": False,
        }
    if solo_km:
        e = min(solo_km, key=lambda x: x.restante_km)
        return {
            "icono": "event_upcoming",
            "titulo": "Próximo mantenimiento",
            "valor": e.recordatorio.get_tipo_display(),
            "texto": f"Faltan {texto_distancia(e.restante_km, unidad)}. Cuando tengamos más registros de kilometraje podremos darte una fecha.",
            "base": "",
            "nivel": "neutro",
            "pendiente": False,
        }
    return _pendiente(
        "event_upcoming",
        "Próximo mantenimiento",
        "Registra un servicio de cada tipo programado para que podamos calcular cuándo toca el siguiente.",
    )


def estimar_tendencia(vehiculo, ahora):
    consulta = Alerta.objects.filter(vehiculo=vehiculo)
    ultimos_30 = selector_metricas.conteo_alertas(consulta, ahora - timedelta(days=30))
    ultimos_60 = selector_metricas.conteo_alertas(consulta, ahora - timedelta(days=60))
    actual = ultimos_30["criticas"] + ultimos_30["advertencias"]
    previo = ultimos_60["criticas"] + ultimos_60["advertencias"] - actual
    if actual == 0 and previo == 0:
        valor, texto, nivel = "Sin alertas importantes", "En los últimos 60 días no hubo alertas críticas ni advertencias.", "ok"
    else:
        comparacion = f"{_plural(actual, 'alerta importante', 'alertas importantes')} en los últimos 30 días, frente a {previo} en los 30 anteriores."
        if actual < previo:
            valor, nivel = "Va mejorando", "ok"
        elif actual == previo:
            valor, nivel = "Igual que antes", "neutro"
        else:
            valor, nivel = "Hay más avisos que antes", "aviso"
        texto = f"Tuviste {comparacion}"
    return {
        "icono": "trending_up" if nivel == "aviso" else "trending_flat" if nivel == "neutro" else "trending_down",
        "titulo": "Cómo vienen tus alertas",
        "valor": valor,
        "texto": texto,
        "base": "Cuenta las críticas y las advertencias.",
        "nivel": nivel,
        "pendiente": False,
    }


def estimar_rendimiento(vehiculo, cliente):
    tramos = selector_control.consumo(vehiculo).tramos
    if not tramos:
        return _pendiente(
            "local_gas_station",
            "Cuánto te rinde el combustible",
            "Anota recargas con el tanque lleno (dos como mínimo) y calcularemos cuánto te rinde cada tanque.",
        )
    ultimo = tramos[-1]
    texto_ultimo = texto_consumo(ultimo.km, ultimo.litros, cliente.unidad_distancia, cliente.unidad_volumen)
    base = {"icono": "local_gas_station", "titulo": "Cuánto te rinde el combustible", "pendiente": False}
    if len(tramos) < MINIMO_TRAMOS_COMPARAR:
        return {
            **base,
            "valor": texto_ultimo,
            "texto": f"Con al menos {MINIMO_TRAMOS_COMPARAR} tanques llenos podremos compararlo con tu promedio.",
            "base": "Es el rendimiento de tu último tanque.",
            "nivel": "neutro",
        }
    previos = tramos[-6:-1]
    promedio = sum(t.km for t in previos) / float(sum(t.litros for t in previos))
    actual = ultimo.km / float(ultimo.litros)
    diferencia = (actual - promedio) * 100 / promedio
    if diferencia <= -UMBRAL_RENDIMIENTO:
        valor, nivel = "Gastaste más de lo habitual", "aviso"
        texto = f"Tu último tanque ({texto_ultimo}) rindió {abs(round(diferencia))}% menos que tu promedio reciente."
    elif diferencia >= UMBRAL_RENDIMIENTO:
        valor, nivel = "Te rindió más de lo habitual", "ok"
        texto = f"Tu último tanque ({texto_ultimo}) rindió {round(diferencia)}% más que tu promedio reciente."
    else:
        valor, nivel = "Parecido a lo habitual", "neutro"
        texto = f"Tu último tanque rindió {texto_ultimo}, casi igual que tu promedio reciente."
    return {**base, "valor": valor, "texto": texto, "base": f"Compara con tus {len(previos)} tanques anteriores.", "nivel": nivel}


def estimaciones(vehiculo, cliente, estados, hoy, ahora):
    puntos = selector_control_metricas.puntos_kilometraje(vehiculo, hoy - timedelta(days=VENTANA_RITMO_DIAS))
    ritmo, item_ritmo = estimar_ritmo(puntos, cliente.unidad_distancia)
    return [
        item_ritmo,
        estimar_servicio(estados, ritmo, hoy, cliente.unidad_distancia),
        estimar_tendencia(vehiculo, ahora),
        estimar_rendimiento(vehiculo, cliente),
    ]


# ---------- Todo junto ----------

def construir(cliente, vehiculo, ahora=None):
    """El contexto del resumen del vehículo (sin lo que ya traía la pantalla: vehículo, dispositivo y monitores)."""
    ahora = ahora or timezone.now()
    hoy = timezone.localdate()
    dispositivo = vehiculo.dispositivo
    estados = selector_control.estados_recordatorios(vehiculo, hoy)
    anotar_estados(estados, cliente)
    vencidos = sum(1 for e in estados if e.estado == "vencido")
    proximos = sum(1 for e in estados if e.estado == "proximo")
    semana = selector_alertas.conteo_de_vehiculo(vehiculo, dias=DIAS_ATENCION)
    importantes = selector_alertas.alertas_importantes(vehiculo, DIAS_ATENCION)
    pendientes, total_pendientes = atencion(importantes, estados, cliente.unidad_distancia)
    desde = desde_para(DIAS_GRAFICAS, hoy)
    inicio = inicio_de(desde)
    return {
        "estado": estado_general(
            semana["criticas"], semana["advertencias"], vencidos, proximos, bool(dispositivo.ultima_sincronizacion)
        ),
        "dias_atencion": DIAS_ATENCION,
        "atencion": pendientes,
        "atencion_total": total_pendientes,
        "lecturas": lecturas(vehiculo, cliente, ahora),
        "aviso_lecturas": AVISO_LECTURAS,
        "estimaciones": estimaciones(vehiculo, cliente, estados, hoy, ahora),
        "aviso_estimaciones": AVISO_ESTIMACIONES,
        "primeros_pasos": dispositivo.ultima_sincronizacion is None,
        "graficas": {
            "tipos": graficas.tipos_de_alerta(vehiculo, inicio, f"en los últimos {DIAS_GRAFICAS} días"),
            "alertas": graficas.alertas_en_el_tiempo(vehiculo, desde, hoy, DIA, inicio),
        },
    }
