"""Texto legible de los datos que reporta el dispositivo."""

MONITORES = (
    ("misfire", "Fallos de encendido"),
    ("fuel", "Sistema de combustible"),
    ("comp", "Componentes"),
    ("cat", "Catalizador"),
    ("evap", "Sistema EVAP"),
    ("o2", "Sensor de oxígeno"),
)
ESTADOS = {"o": "Completo", "i": "Incompleto", "n": "No disponible"}


def monitores_legibles(texto):
    """'oinnoo' -> [('Fallos de encendido', 'Completo', 'o'), ...]. Vacío si no hay datos."""
    texto = (texto or "").strip()
    if len(texto) != len(MONITORES):
        return []
    return [(nombre, ESTADOS.get(letra, "No disponible"), letra) for (_, nombre), letra in zip(MONITORES, texto)]
