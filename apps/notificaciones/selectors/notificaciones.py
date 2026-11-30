"""Consultas de las notificaciones de una persona."""
from apps.notificaciones.models import Notificacion


def de_usuario(usuario):
    return Notificacion.objects.filter(usuario=usuario)


def no_leidas(usuario):
    return de_usuario(usuario).filter(leida_en__isnull=True)


def cantidad_no_leidas(usuario):
    return no_leidas(usuario).count()


def recientes(usuario, limite=6):
    return list(de_usuario(usuario)[:limite])
