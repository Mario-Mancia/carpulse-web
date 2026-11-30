"""Cómo se ve cada cosa en la app. Todo sale en las unidades del cliente (km o millas, litros o galones)."""
import re

from apps.core.unidades import texto_distancia
from apps.movil.respuestas import fecha_hora
from apps.notificaciones.models.notificacion import ICONOS
from apps.telemetria.explicaciones import explicar
from apps.vehiculos.presentacion import monitores_legibles


def usuario_de(usuario):
    return {"id": usuario.pk, "correo": usuario.correo, "nombres": usuario.nombres, "apellidos": usuario.apellidos}


def cliente_de(cliente):
    return {
        "id": cliente.pk,
        "nombres": cliente.nombres,
        "apellidos": cliente.apellidos,
        "correo": cliente.correo,
        "telefono": cliente.telefono,
        "unidad_distancia": cliente.unidad_distancia,
        "unidad_volumen": cliente.unidad_volumen,
        "notificar_correo": cliente.notificar_correo,
    }


def sesion_de(token, registro, usuario, cliente):
    return {
        "token": token,
        "expira_en": fecha_hora(registro.expira_en),
        "usuario": usuario_de(usuario),
        "cliente": cliente_de(cliente),
    }


# ---------- Vehículos ----------

def dispositivo_de(dispositivo):
    if dispositivo is None:
        return None
    return {
        "serial": dispositivo.serial,
        "ultima_sincronizacion": fecha_hora(dispositivo.ultima_sincronizacion),
        "firmware_version": dispositivo.firmware_version,
        "protocolo": dispositivo.protocolo,
        "bloqueado": dispositivo.bloqueado,
        "bloqueado_motivo": dispositivo.bloqueado_motivo if dispositivo.bloqueado else None,
        "vinculado_en": fecha_hora(dispositivo.vinculado_en),
    }


def vehiculo_de(vehiculo, cliente, conteo=None, detalle=False):
    datos = {
        "id": vehiculo.pk,
        "alias": vehiculo.alias,
        "marca": vehiculo.marca,
        "modelo": vehiculo.modelo,
        "anio": vehiculo.anio,
        "placa": vehiculo.placa,
        "descripcion": vehiculo.descripcion,
        "dispositivo": dispositivo_de(vehiculo.dispositivo),
        "conteo": conteo or {"criticas": 0, "advertencias": 0},
    }
    if detalle:
        km = vehiculo.odometro_km
        datos.update(
            {
                "vin": vehiculo.vin,
                "protocolo_obd": vehiculo.protocolo_obd,
                "odometro_km": km,
                "odometro_texto": texto_distancia(km, cliente.unidad_distancia) if km is not None else None,
                "odometro_en": fecha_hora(vehiculo.odometro_en),
                "monitores": [
                    {"nombre": nombre, "estado": estado, "codigo": codigo}
                    for nombre, estado, codigo in monitores_legibles(vehiculo.monitores)
                ],
            }
        )
    return datos


def alerta_de(alerta, con_explicacion=False):
    """Requiere haber pasado la alerta por telemetria.presentacion.anotar (agrega .texto y .clase)."""
    datos = {
        "id": alerta.pk,
        "tipo": alerta.tipo,
        "tipo_texto": alerta.get_tipo_display(),
        "severidad": alerta.severidad,
        "severidad_texto": alerta.get_severidad_display(),
        "titulo": alerta.texto.titulo,
        "detalle": alerta.texto.detalle,
        "codigo": alerta.codigo,
        "valores": [alerta.valor_1, alerta.valor_2, alerta.valor_3],
        "ocurrida_en": fecha_hora(alerta.ocurrida_en),
        "hora_exacta": alerta.hora_exacta,
        "clase": alerta.clase,
    }
    if con_explicacion:
        datos["explicacion"] = explicar(alerta.tipo, alerta.severidad)._asdict()
    return datos


# ---------- Control del vehículo ----------

def mantenimiento_de(m):
    """`m` debe haber pasado por control.presentacion.anotar_mantenimientos."""
    return {
        "id": m.pk,
        "tipo": m.tipo,
        "tipo_texto": m.tipo_texto,
        "fecha": m.fecha,
        "kilometraje": m.kilometraje,
        "km_texto": m.km_texto,
        "costo": m.costo,
        "costo_texto": m.costo_texto,
        "taller": m.taller,
        "notas": m.notas,
    }


def recarga_de(r):
    """`r` debe haber pasado por control.presentacion.anotar_recargas."""
    return {
        "id": r.pk,
        "fecha": r.fecha,
        "kilometraje": r.kilometraje,
        "km_texto": r.km_texto,
        "litros": r.litros,
        "litros_texto": r.litros_texto,
        "costo": r.costo,
        "costo_texto": r.costo_texto,
        "tanque_lleno": r.tanque_lleno,
    }


def estado_de(e):
    """Un EstadoRecordatorio ya anotado (control.presentacion.anotar_estados)."""
    r = e.recordatorio
    return {
        "id": r.pk,
        "tipo": r.tipo,
        "tipo_texto": r.get_tipo_display(),
        "activo": r.activo,
        "cada_km": r.cada_km,
        "cada_dias": r.cada_dias,
        "cada_texto": e.cada_texto,
        "estado": e.estado,
        "estado_texto": e.etiqueta,
        "clase": e.clase,
        "detalle": e.detalle,
        "restante_km": e.restante_km,
        "restante_dias": e.restante_dias,
        "proximo_km": e.proximo_km,
        "proximo_fecha": e.proximo_fecha,
        "proximo_texto": e.proximo_texto,
        "ultimo_texto": e.ultimo_texto,
    }


def recordatorio_de(r):
    return {
        "id": r.pk,
        "tipo": r.tipo,
        "tipo_texto": r.get_tipo_display(),
        "activo": r.activo,
        "cada_km": r.cada_km,
        "cada_dias": r.cada_dias,
    }


def tramo_de(t):
    """Un Tramo ya anotado (control.presentacion.anotar_tramos)."""
    return {
        "fecha": t.recarga.fecha,
        "km": t.km,
        "litros": t.litros,
        "km_texto": t.km_texto,
        "litros_texto": t.litros_texto,
        "rendimiento_texto": t.rendimiento_texto,
    }


# ---------- Soporte ----------

def ticket_de(ticket, usuario=None, mensajes=None):
    datos = {
        "id": ticket.pk,
        "numero": ticket.numero,
        "asunto": ticket.asunto,
        "categoria": ticket.categoria,
        "categoria_texto": ticket.get_categoria_display(),
        "estado": ticket.estado,
        "estado_texto": ticket.get_estado_display(),
        "vehiculo": {"id": ticket.vehiculo_id, "alias": ticket.vehiculo.alias} if ticket.vehiculo_id else None,
        "atendido_por": ticket.asignado_a.nombres if ticket.asignado_a_id else None,
        "creado_en": fecha_hora(ticket.creado_en),
        "ultima_actividad_en": fecha_hora(ticket.ultima_actividad_en),
        "resuelto_en": fecha_hora(ticket.resuelto_en),
        "cerrado_en": fecha_hora(ticket.cerrado_en),
        "calificacion": ticket.calificacion,
        "comentario_calificacion": ticket.comentario_calificacion,
        "puede_responder": not ticket.esta_cerrado,
        "puede_calificar": ticket.se_puede_calificar,
    }
    if mensajes is not None:
        datos["mensajes"] = [mensaje_de(m, usuario) for m in mensajes]
    return datos


def mensaje_de(mensaje, usuario):
    return {
        "id": mensaje.pk,
        "tipo": mensaje.tipo,
        "autor": mensaje.autor.nombres if mensaje.autor_id else None,
        "es_mio": bool(usuario is not None and mensaje.autor_id == usuario.pk and mensaje.tipo == "cliente"),
        "texto": mensaje.texto,
        "creado_en": fecha_hora(mensaje.creado_en),
    }


# ---------- Notificaciones ----------

_DESTINOS = (
    (re.compile(r"^/cliente/soporte/(\d+)/"), "ticket"),
    (re.compile(r"^/cliente/vehiculos/(\d+)/control/recordatorios/"), "recordatorios"),
    (re.compile(r"^/cliente/vehiculos/(\d+)/alertas/"), "alertas"),
    (re.compile(r"^/cliente/vehiculos/(\d+)/"), "vehiculo"),
)


def destino_de(enlace):
    """Traduce el enlace web de un aviso a la pantalla de la app: {"pantalla": ..., "id": ...}."""
    for patron, pantalla in _DESTINOS:
        coincide = patron.match(enlace or "")
        if coincide:
            return {"pantalla": pantalla, "id": int(coincide.group(1))}
    return {"pantalla": "inicio", "id": None}


def grafica_de(g):
    """Una gráfica para la app: lo que sirve para dibujarla (sin la tabla ni la copia de las series de la web)."""
    return {clave: valor for clave, valor in g.items() if clave not in ("series", "tabla", "id_datos")}


def notificacion_de(n):
    return {
        "id": n.pk,
        "tipo": n.tipo,
        "tipo_texto": n.get_tipo_display(),
        "nivel": n.nivel,
        "icono": ICONOS.get(n.tipo, "notifications"),
        "titulo": n.titulo,
        "mensaje": n.mensaje,
        "vehiculo_id": n.vehiculo_id,
        "destino": destino_de(n.enlace),
        "leida": n.leida_en is not None,
        "creada_en": fecha_hora(n.creada_en),
        "leida_en": fecha_hora(n.leida_en),
    }
