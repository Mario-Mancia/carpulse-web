"""Conversión entre las unidades que elige el cliente (km o millas, litros o galones) y las que se guardan (km y litros)."""
from decimal import ROUND_HALF_UP, Decimal

KM_POR_MILLA = Decimal("1.609344")
LITROS_POR_GALON = Decimal("3.785411784")
_ENTERO = Decimal("1")
_CENTESIMA = Decimal("0.01")


def _dec(valor):
    return valor if isinstance(valor, Decimal) else Decimal(str(valor))


def a_km(valor, unidad):
    """Kilómetros enteros a partir de lo que escribió el cliente (en `unidad`: KM o MI)."""
    valor = _dec(valor)
    if unidad == "MI":
        valor *= KM_POR_MILLA
    return int(valor.quantize(_ENTERO, rounding=ROUND_HALF_UP))


def de_km(km, unidad):
    km = _dec(km)
    if unidad == "MI":
        km /= KM_POR_MILLA
    return int(km.quantize(_ENTERO, rounding=ROUND_HALF_UP))


def a_litros(valor, unidad):
    valor = _dec(valor)
    if unidad == "GAL":
        valor *= LITROS_POR_GALON
    return valor.quantize(_CENTESIMA, rounding=ROUND_HALF_UP)


def de_litros(litros, unidad):
    litros = _dec(litros)
    if unidad == "GAL":
        litros /= LITROS_POR_GALON
    return litros.quantize(_CENTESIMA, rounding=ROUND_HALF_UP)


def sigla_distancia(unidad):
    return "mi" if unidad == "MI" else "km"


def sigla_volumen(unidad):
    return "gal" if unidad == "GAL" else "L"


def _con_espacios(texto):
    return texto.replace(",", " ")


def texto_distancia(km, unidad):
    return f"{_con_espacios(format(de_km(km, unidad), ','))} {sigla_distancia(unidad)}"


def texto_volumen(litros, unidad):
    return f"{_con_espacios(format(de_litros(litros, unidad), ',.2f'))} {sigla_volumen(unidad)}"


def texto_consumo(km, litros, unidad_distancia, unidad_volumen):
    """Rendimiento (distancia por unidad de volumen) en las unidades del cliente; '—' si no se puede calcular."""
    km, litros = _dec(km), _dec(litros)
    if litros <= 0:
        return "—"
    distancia = km / KM_POR_MILLA if unidad_distancia == "MI" else km
    volumen = litros / LITROS_POR_GALON if unidad_volumen == "GAL" else litros
    return f"{distancia / volumen:.1f} {sigla_distancia(unidad_distancia)}/{sigla_volumen(unidad_volumen)}"


def rendimiento_valor(km, litros, unidad_distancia, unidad_volumen):
    """Rendimiento como número (distancia por unidad de volumen, en las unidades del cliente); None si no se puede."""
    km, litros = _dec(km), _dec(litros)
    if litros <= 0:
        return None
    distancia = km / KM_POR_MILLA if unidad_distancia == "MI" else km
    volumen = litros / LITROS_POR_GALON if unidad_volumen == "GAL" else litros
    return float(distancia / volumen)


def texto_costo(valor):
    if valor is None:
        return "—"
    return f"${_con_espacios(format(_dec(valor), ',.2f'))}"
