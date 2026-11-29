from itertools import count

from django.utils import timezone

from apps.dispositivos.services.dispositivos import crear_lote, vincular_dispositivo
from apps.telemetria.models import Alerta
from apps.usuarios.models import Usuario
from apps.usuarios.tests.utiles import crear_administrador, crear_cliente

_lotes = count(1)


def _actor():
    return Usuario.objects.filter(correo="generador@example.com").first() or crear_administrador(
        correo="generador@example.com", codigo="EMP-990"
    )


def tarjetas_nuevas(cantidad=1):
    """[(serial, codigo), ...] de dispositivos nuevos y sin vincular."""
    _, tarjetas = crear_lote(nombre=f"Lote de prueba {next(_lotes)}", cantidad=cantidad, actor=_actor())
    return tarjetas


def cliente_con_dispositivo(correo="cliente@example.com"):
    """(usuario, dispositivo, codigo): un cliente con su tarjeta ya vinculada (y su vehículo creado)."""
    usuario = crear_cliente(correo)
    serial, codigo = tarjetas_nuevas(1)[0]
    dispositivo = vincular_dispositivo(serial=serial, codigo=codigo, cliente=usuario.cliente)
    return usuario, dispositivo, codigo


def crear_alerta(dispositivo, n=1, **extra):
    datos = {
        "dispositivo": dispositivo,
        "vehiculo": dispositivo.vehiculo,
        "id_evento": f"1-{n}",
        "tipo": "ect",
        "severidad": 2,
        "valor_1": 110.0,
        "ocurrida_en": timezone.now(),
    }
    datos.update(extra)
    return Alerta.objects.create(**datos)


def evento(n=1, boot=7, tipo="ect", sev=2, codigo="", v=(115.0,), t=5000, e=None):
    datos = {"id": f"{boot}-{n}", "t": t, "k": tipo, "s": sev, "c": codigo, "v": list(v)}
    if e is not None:
        datos["e"] = e
    return datos


def carga(eventos, boot=7, up=60000, epoch=0, vin="", yr=0, proto="", mon="", serial=None):
    datos = {"boot": boot, "up": up, "epoch": epoch, "vin": vin, "yr": yr, "proto": proto, "mon": mon, "events": eventos}
    if serial:
        datos["serial"] = serial
    return datos
