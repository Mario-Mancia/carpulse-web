"""Texto en español de cada alerta que genera el dispositivo."""
from collections import namedtuple

Texto = namedtuple("Texto", "titulo detalle")

KM_A_MILLAS = 0.621371
SEVERIDAD_CLASE = {0: "secondary", 1: "warning", 2: "danger"}


def _unir(*partes):
    return " · ".join(p for p in partes if p)


def _distancia(km, unidad):
    if km is None:
        return None
    if unidad == "MI":
        return f"{km * KM_A_MILLAS:.0f} mi"
    return f"{km:.0f} km"


def _es_falla_de_encendido(codigo):
    return bool(codigo) and len(codigo) == 5 and codigo.startswith("P030") and codigo[4] in "012345678"


def describir(alerta, unidad_distancia="KM"):
    """Devuelve Texto(titulo, detalle) para mostrar una alerta al cliente."""
    v1, v2, v3 = alerta.valor_1, alerta.valor_2, alerta.valor_3
    codigo = alerta.codigo or ""
    nivel = alerta.severidad
    tipo = alerta.tipo

    if tipo == "ect":
        titulo = "Sobrecalentamiento del motor" if nivel >= 2 else "Temperatura del motor elevada"
        return Texto(titulo, _unir(v1 is not None and f"{v1:.0f} °C"))
    if tipo == "volt":
        titulo = "Voltaje de la batería crítico" if nivel >= 2 else "Voltaje de la batería fuera de rango"
        return Texto(titulo, _unir(v1 is not None and f"{v1:.1f} V"))
    if tipo == "ltft":
        titulo = "Mezcla de combustible muy desajustada" if nivel >= 2 else "Mezcla de combustible desajustada"
        return Texto(titulo, _unir(v1 is not None and f"Ajuste a largo plazo {v1:+.1f} %"))
    if tipo == "mil":
        recorrido = _distancia(v1, unidad_distancia)
        return Texto("Luz MIL (check engine) encendida", f"Recorrido con la luz encendida: {recorrido}" if recorrido else "")
    if tipo == "dtc":
        titulo = f"Código de falla {codigo}" if codigo else "Código de falla"
        extra = "Posible falla de encendido de un cilindro" if _es_falla_de_encendido(codigo) else ""
        return Texto(titulo, _unir("Código nuevo detectado", extra))
    if tipo == "ff":
        titulo = f"Datos congelados del código {codigo}" if codigo else "Datos congelados de una falla"
        return Texto(
            titulo,
            _unir(
                v1 is not None and f"{v1:.0f} RPM",
                v2 is not None and f"Motor {v2:.0f} °C",
                v3 is not None and f"Combustible {v3:+.1f} %",
            ),
        )
    if tipo == "cab":
        return Texto("Temperatura alta en la cabina", _unir(v1 is not None and f"{v1:.1f} °C"))
    if tipo == "gas":
        titulo = "Gas detectado en la cabina (nivel crítico)" if nivel >= 2 else "Gas detectado en la cabina"
        return Texto(titulo, _unir(v1 is not None and f"Lectura del sensor: {v1:.0f}"))
    if tipo == "fuel":
        titulo = "Combustible casi agotado" if nivel >= 2 else "Nivel de combustible bajo"
        return Texto(titulo, _unir(v1 is not None and f"{v1:.0f} % del tanque"))
    if tipo == "hw":
        sensor = codigo or "del dispositivo"
        if v1 is not None and v1 >= 0.5:
            return Texto(f"Sensor {sensor} funcionando de nuevo", "")
        return Texto(f"Sensor {sensor} sin lectura", "El dispositivo seguirá funcionando sin ese dato.")
    return Texto("Alerta", "")


def anotar(alertas, unidad_distancia="KM"):
    """Agrega a cada alerta .texto (titulo, detalle) y .clase (color Bootstrap). Devuelve la misma lista."""
    lista = list(alertas)
    for alerta in lista:
        alerta.texto = describir(alerta, unidad_distancia)
        alerta.clase = SEVERIDAD_CLASE.get(alerta.severidad, "secondary")
    return lista
