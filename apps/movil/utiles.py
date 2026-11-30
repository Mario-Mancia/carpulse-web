"""Utilidades de las vistas móviles."""


def con_valores_actuales(clase_formulario, instancia, recibido):
    """Para editar con PUT o PATCH: lo que la app no manda conserva su valor actual.

    (Un campo ausente en un formulario de Django cuenta como vacío; por eso se completa con lo que ya está guardado.)
    """
    datos = {nombre: getattr(instancia, nombre) for nombre in clase_formulario.base_fields}
    datos.update({nombre: valor for nombre, valor in recibido.items() if nombre in clase_formulario.base_fields})
    return datos
