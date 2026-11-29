"""Textos de los registros de control en las unidades del cliente."""
from apps.core.unidades import texto_consumo, texto_costo, texto_distancia, texto_volumen


def anotar_mantenimientos(mantenimientos, cliente):
    lista = list(mantenimientos)
    for m in lista:
        m.tipo_texto = m.get_tipo_display()
        m.km_texto = texto_distancia(m.kilometraje, cliente.unidad_distancia)
        m.costo_texto = texto_costo(m.costo)
    return lista


def anotar_recargas(recargas, cliente):
    lista = list(recargas)
    for r in lista:
        r.km_texto = texto_distancia(r.kilometraje, cliente.unidad_distancia)
        r.litros_texto = texto_volumen(r.litros, cliente.unidad_volumen)
        r.costo_texto = texto_costo(r.costo)
    return lista


def anotar_tramos(tramos, cliente):
    for t in tramos:
        t.rendimiento_texto = texto_consumo(t.km, t.litros, cliente.unidad_distancia, cliente.unidad_volumen)
        t.km_texto = texto_distancia(t.km, cliente.unidad_distancia)
        t.litros_texto = texto_volumen(t.litros, cliente.unidad_volumen)
    return tramos


def _plural(cantidad, singular, plural):
    return f"{cantidad} {singular if cantidad == 1 else plural}"


def anotar_estados(estados, cliente):
    """Agrega a cada estado un texto de detalle ('faltan 1 200 km · faltan 40 días') y del último servicio."""
    unidad = cliente.unidad_distancia
    for e in estados:
        partes = []
        if e.restante_km is not None:
            km = texto_distancia(abs(e.restante_km), unidad)
            partes.append(f"faltan {km}" if e.restante_km > 0 else f"pasado por {km}")
        if e.restante_dias is not None:
            dias = _plural(abs(e.restante_dias), "día", "días")
            partes.append(f"faltan {dias}" if e.restante_dias >= 0 else f"pasado por {dias}")
        e.detalle = " · ".join(partes)
        e.ultimo_texto = (
            f"{e.ultimo.fecha:%d/%m/%Y}, a {texto_distancia(e.ultimo.kilometraje, unidad)}" if e.ultimo else ""
        )
        e.proximo_texto = " o ".join(
            p
            for p in (
                texto_distancia(e.proximo_km, unidad) if e.proximo_km is not None else "",
                f"{e.proximo_fecha:%d/%m/%Y}" if e.proximo_fecha else "",
            )
            if p
        )
        r = e.recordatorio
        cada = []
        if r.cada_km:
            cada.append(texto_distancia(r.cada_km, unidad))
        if r.cada_dias:
            cada.append(_plural(r.cada_dias, "día", "días"))
        e.cada_texto = " o ".join(cada)
    return estados

