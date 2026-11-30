"""Acceso de la app: login, Google, registro, confirmación de correo, recuperación y cierre de sesión."""
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError

from apps.movil import errores, limites
from apps.movil.base import VistaApi, VistaPublica
from apps.movil.errores import ErrorApi, validar
from apps.movil.forms import (
    CambiarPasswordForm,
    CorreoForm,
    GoogleForm,
    LoginForm,
    RegistroCorreoForm,
    RegistroGoogleForm,
    nombre_o_vacio,
)
from apps.movil.respuestas import fecha_hora, responder
from apps.movil.serializadores import cliente_de, sesion_de, usuario_de
from apps.movil.servicios import cuentas, google, sesion, tokens

MENSAJE_CONFIRMACION = "Te enviamos un correo para confirmar tu cuenta. Ábrelo y toca el enlace; después inicia sesión."
MENSAJE_RECUPERAR = "Si el correo está registrado, te enviamos un enlace para crear una contraseña nueva."
MENSAJE_REENVIO = "Si la cuenta está pendiente de confirmar, te enviamos el correo de nuevo."


class LoginView(VistaPublica):
    def post(self, request):
        datos = validar(LoginForm(self.cuerpo(request)))
        usuario = sesion.autenticar_con_correo(request, datos["correo"], datos["password"])
        return responder(sesion.abrir(request, usuario, datos["dispositivo"]))


class GoogleView(VistaPublica):
    """Inicia sesión con una cuenta de Google ya registrada. Si no existe: 404 `registro_requerido` con su perfil."""

    def post(self, request):
        datos = validar(GoogleForm(self.cuerpo(request)))
        limites.consumir("google_ip", limites.ip_de(request), 60, 600)
        claims = google.verificar_id_token(datos["id_token"], datos["nonce"])
        usuario = cuentas.iniciar_con_google(request, claims)
        sesion.validar_cuenta_de_cliente(usuario)
        google.marcar_usado(datos["id_token"], claims)
        return responder(sesion.abrir(request, usuario, datos["dispositivo"]))


class RegistroView(VistaPublica):
    """Crea la cuenta (con tarjeta, igual que la web). Con `id_token`+`nonce` es con Google; si no, con correo."""

    def post(self, request):
        cuerpo = self.cuerpo(request)
        limites.consumir("registro_ip", limites.ip_de(request), 30, 3600)
        limites.exigir_tarjeta_libre(request)
        if cuerpo.get("id_token"):
            return self._con_google(request, cuerpo)
        formulario = RegistroCorreoForm(cuerpo)
        if not formulario.is_valid():
            cuentas.penalizar_tarjeta_si_corresponde(request, formulario)
            raise errores.de_formulario(formulario)
        usuario = cuentas.registrar_con_correo(request, formulario.cleaned_data)
        return responder(
            {"requiere_confirmacion": True, "correo": usuario.correo, "mensaje": MENSAJE_CONFIRMACION}, 201
        )

    def _con_google(self, request, cuerpo):
        limites.consumir("google_ip", limites.ip_de(request), 60, 600)
        claims = google.verificar_id_token(str(cuerpo.get("id_token") or ""), str(cuerpo.get("nonce") or ""))
        perfil = google.perfil_de(claims)
        # Si la app no mandó los nombres, se usan los de Google (cuando son válidos).
        datos = dict(cuerpo)
        if not str(datos.get("nombres") or "").strip():
            datos["nombres"] = nombre_o_vacio(perfil["nombres"])
        if not str(datos.get("apellidos") or "").strip():
            datos["apellidos"] = nombre_o_vacio(perfil["apellidos"])
        formulario = RegistroGoogleForm(datos)
        if not formulario.is_valid():
            cuentas.penalizar_tarjeta_si_corresponde(request, formulario)
            raise errores.de_formulario(formulario)
        usuario = cuentas.registrar_con_google(request, claims, formulario.cleaned_data)
        google.marcar_usado(formulario.cleaned_data["id_token"], claims)
        respuesta = sesion.abrir(request, usuario, str(cuerpo.get("dispositivo") or ""))
        respuesta["requiere_confirmacion"] = False
        return responder(respuesta, 201)


class ReenviarConfirmacionView(VistaPublica):
    def post(self, request):
        datos = validar(CorreoForm(self.cuerpo(request)))
        correo = datos["correo"].strip().lower()
        limites.consumir("reenviar_ip", limites.ip_de(request), 20, 3600)
        limites.consumir("reenviar", correo, 3, 3600)
        cuentas.reenviar_confirmacion(request, correo)
        return responder({"mensaje": MENSAJE_REENVIO})


class RecuperarView(VistaPublica):
    def post(self, request):
        datos = validar(CorreoForm(self.cuerpo(request)))
        correo = datos["correo"].strip().lower()
        limites.consumir("recuperar_ip", limites.ip_de(request), 20, 3600)
        limites.consumir("recuperar", correo, 3, 3600)
        cuentas.recuperar_password(request, correo)
        return responder({"mensaje": MENSAJE_RECUPERAR})


class SesionView(VistaApi):
    """Los datos de la sesión actual (para abrir la app sin volver a pedir la contraseña)."""

    def get(self, request):
        return responder(
            {
                "expira_en": fecha_hora(request.token.expira_en),
                "usuario": usuario_de(request.usuario),
                "cliente": cliente_de(request.cliente),
            }
        )


class CambiarPasswordView(VistaApi):
    def post(self, request):
        datos = validar(CambiarPasswordForm(self.cuerpo(request)))
        usuario = request.usuario
        if not usuario.has_usable_password():
            raise errores.regla(
                "Tu cuenta entra con Google y no tiene contraseña. Usa «Olvidé mi contraseña» para crear una."
            )
        maximo, ventana = limites.bloqueo_de_acceso()
        if limites.bloqueado("cambiar_password", usuario.pk, maximo):
            raise ErrorApi(429, "demasiados_intentos", "Demasiados intentos. Inténtalo más tarde.",
                           cabeceras={"Retry-After": str(ventana)})
        if not usuario.check_password(datos["password_actual"]):
            limites.fallo("cambiar_password", usuario.pk, ventana)
            raise errores.datos_invalidos({"password_actual": ["La contraseña actual no es correcta."]})
        limites.limpiar("cambiar_password", usuario.pk)
        try:
            password_validation.validate_password(datos["password_nueva"], usuario)
        except ValidationError as error:
            raise errores.datos_invalidos({"password_nueva": list(error.messages)}, error.messages[0])
        usuario.set_password(datos["password_nueva"])
        usuario.save(update_fields=["password"])
        cerradas = tokens.revocar_otros(usuario, excepto_pk=request.token.pk)
        return responder({"mensaje": "Cambiaste tu contraseña.", "sesiones_cerradas": cerradas})


class RefrescarView(VistaApi):
    """Cambia el token por uno nuevo (con la vigencia completa) y revoca el anterior."""

    def post(self, request):
        token, registro = tokens.emitir(
            request.usuario, dispositivo=request.token.dispositivo, ip=limites.ip_de(request)
        )
        tokens.revocar(request.token)
        return responder(sesion_de(token, registro, request.usuario, request.cliente))


class LogoutView(VistaApi):
    def post(self, request):
        tokens.revocar(request.token)
        return responder({"ok": True})
