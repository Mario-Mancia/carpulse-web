"""Alta, edición y contraseña del personal (solo Administrator). Todo queda en la auditoría."""
import secrets

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.auditoria import acciones
from apps.auditoria.services.registro import registrar
from apps.usuarios.constants import GRUPO_ADMINISTRADOR
from apps.usuarios.models import Empleado, Usuario
from apps.usuarios.selectors.personal import rol_de
from apps.usuarios.services import usuarios as base
from apps.usuarios.services.usuarios import ErrorUsuarios
from apps.usuarios.sesiones import cerrar_otras_sesiones

# Sin 0/O/1/I/l para que se pueda dictar o copiar sin confundirse.
ALFABETO_CLAVE = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generar_clave(largo=14):
    for _ in range(20):
        clave = "".join(secrets.choice(ALFABETO_CLAVE) for _ in range(largo))
        if not (any(c.islower() for c in clave) and any(c.isupper() for c in clave) and any(c.isdigit() for c in clave)):
            continue
        try:
            password_validation.validate_password(clave)
        except ValidationError:
            continue
        return clave
    raise ErrorUsuarios("No se pudo generar una contraseña segura. Intente de nuevo.")


def _exigir_administrador(actor):
    if actor is None or not actor.tiene_algun_rol((GRUPO_ADMINISTRADOR,)):
        raise ErrorUsuarios("Solo un administrador puede gestionar al personal.")


@transaction.atomic
def crear_personal(
    *, actor, correo, nombres, apellidos, telefono, rol, codigo_empleado, cargo, fecha_contratacion=None, clave=None
):
    """Crea un empleado. Devuelve (usuario, clave_generada); clave_generada es None si el admin escribió una."""
    _exigir_administrador(actor)
    generada = not clave
    clave = clave or generar_clave()
    usuario = base.crear_empleado(
        correo=correo,
        nombres=nombres,
        apellidos=apellidos,
        telefono=telefono,
        rol=rol,
        password=clave,
        codigo_empleado=codigo_empleado,
        cargo=cargo,
        fecha_contratacion=fecha_contratacion,
    )
    registrar(actor, acciones.EMPLEADO_CREADO, "empleado", usuario.pk, usuario.correo, f"Rol: {rol}; cargo: {cargo}")
    return usuario, (clave if generada else None)


@transaction.atomic
def editar_personal(actor, usuario_id, datos):
    """Edita un empleado con las reglas de `actualizar_usuario` (último administrador, uno mismo...)."""
    _exigir_administrador(actor)
    antes = Usuario.objects.select_related("estado").prefetch_related("groups").get(pk=usuario_id)
    empleado = Empleado.objects.filter(usuario_id=usuario_id).first()
    if empleado is None:
        raise ErrorUsuarios("La cuenta indicada no es de un empleado.")
    rol_antes, estado_antes, activo_antes = rol_de(antes), antes.estado, empleado.activo

    usuario = base.actualizar_usuario(usuario_id, actor, datos)

    cambios = []
    if rol_antes != datos.get("rol"):
        cambios.append(f"rol {rol_antes} → {datos.get('rol')}")
    if estado_antes.pk != datos["estado"].pk:
        cambios.append(f"estado {estado_antes.nombre} → {datos['estado'].nombre}")
    if activo_antes != bool(datos.get("empleado_activo")):
        cambios.append("perfil de empleado " + ("activado" if datos.get("empleado_activo") else "desactivado"))
    registrar(
        actor, acciones.EMPLEADO_EDITADO, "empleado", usuario.pk, usuario.correo,
        "; ".join(cambios) or "Datos personales",
    )
    return usuario


@transaction.atomic
def restablecer_clave(actor, usuario_id):
    """Genera una contraseña nueva para un empleado, cierra sus sesiones y la devuelve (se muestra una vez)."""
    _exigir_administrador(actor)
    if actor.pk == int(usuario_id):
        raise ErrorUsuarios("Para cambiar su propia contraseña use la opción de cambiar contraseña de su cuenta.")
    usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
    if not Empleado.objects.filter(usuario=usuario).exists():
        raise ErrorUsuarios("Solo se puede restablecer la contraseña de empleados.")
    clave = generar_clave()
    usuario.set_password(clave)
    usuario.save(update_fields=["password"])
    cerrar_otras_sesiones(usuario)
    cerrar_otras_sesiones(usuario, canal="api")
    registrar(actor, acciones.CLAVE_RESTABLECIDA, "empleado", usuario.pk, usuario.correo)
    return clave
