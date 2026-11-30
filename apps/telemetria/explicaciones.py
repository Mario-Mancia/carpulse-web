"""Qué significa cada alerta y qué puede hacer la persona, en palabras sencillas (Fase 9.5)."""
from collections import namedtuple

Explicacion = namedtuple("Explicacion", "que_significa que_hacer urgencia nivel")

URGENCIAS = {
    2: ("Atiéndelo pronto", "alta"),
    1: ("Conviene revisarlo", "media"),
    0: ("Solo para tu información", "baja"),
}

# tipo -> (qué significa, qué hacer cuando es crítica, qué hacer cuando es una advertencia)
TEXTOS = {
    "ect": (
        "El motor está más caliente de lo normal.",
        "Detente en un lugar seguro, apaga el motor y espera a que se enfríe antes de abrir el cofre. "
        "Revisa el nivel del refrigerante y, si vuelve a pasar, llévalo al taller.",
        "Maneja con calma y revisa el nivel del refrigerante cuando el motor esté frío.",
    ),
    "volt": (
        "La batería o el sistema que la carga no están dando el voltaje correcto.",
        "Pide que revisen la batería y el alternador pronto: el vehículo podría no volver a encender.",
        "Haz revisar la batería y el alternador en tu próxima visita al taller.",
    ),
    "ltft": (
        "La mezcla de aire y combustible está desajustada, y eso puede subir el consumo.",
        "Pide una revisión en el taller (sensores, inyectores o fugas de aire) antes de que dañe el motor.",
        "Menciónalo en tu próxima revisión: puede haber un sensor sucio o una pequeña fuga de aire.",
    ),
    "mil": (
        "El vehículo detectó una falla y encendió la luz de «check engine».",
        "Programa una revisión con escáner en el taller. Si la luz parpadea, deja de usar el vehículo.",
        "Programa una revisión con escáner en el taller cuando puedas.",
    ),
    "dtc": (
        "El vehículo guardó un código de falla.",
        "Anota el código que ves aquí y llévalo al taller para que lo interpreten.",
        "Anota el código que ves aquí y menciónalo en tu próxima revisión.",
    ),
    "ff": (
        "Es una «foto» de cómo estaba el motor justo cuando ocurrió una falla.",
        "Muéstrasela al mecánico: le ayuda a encontrar la causa.",
        "Muéstrasela al mecánico: le ayuda a encontrar la causa.",
    ),
    "cab": (
        "Hace mucho calor dentro de la cabina.",
        "No dejes personas ni mascotas dentro del vehículo y ventílalo antes de usarlo.",
        "Procura estacionar en la sombra y ventila el vehículo antes de subir.",
    ),
    "gas": (
        "El sensor detectó gas dentro de la cabina.",
        "Detente, ventila y baja del vehículo. Que lo revisen antes de volver a usarlo.",
        "Ventila el vehículo y, si el aviso se repite, que lo revisen en el taller.",
    ),
    "fuel": (
        "Queda poco combustible en el tanque.",
        "Recarga lo antes posible para no quedarte detenido.",
        "Planea recargar pronto.",
    ),
    "hw": (
        "Un sensor de la tarjeta dejó de dar lectura.",
        "El resto sigue funcionando. Si pasa varios días, escríbenos desde Soporte.",
        "El resto sigue funcionando. Si pasa varios días, escríbenos desde Soporte.",
    ),
}

GENERICA = (
    "El dispositivo registró un aviso.",
    "Revisa los detalles y, si tienes dudas, escríbenos desde Soporte.",
    "Revisa los detalles y, si tienes dudas, escríbenos desde Soporte.",
)


def explicar(tipo, severidad):
    """Explicacion(que_significa, que_hacer, urgencia, nivel) de una alerta; nivel es "alta", "media" o "baja"."""
    significado, critica, advertencia = TEXTOS.get(tipo, GENERICA)
    urgencia, nivel = URGENCIAS.get(severidad, URGENCIAS[0])
    if severidad >= 2:
        hacer = critica
    elif severidad == 1:
        hacer = advertencia
    else:
        hacer = "No tienes que hacer nada: es solo informativo."
    return Explicacion(significado, hacer, urgencia, nivel)
