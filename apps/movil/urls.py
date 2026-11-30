from django.urls import path, re_path

from apps.movil.base import RutaDesconocida
from apps.movil.views import auth, control, cuenta, notificaciones, publico, soporte, vehiculos

app_name = "movil"

urlpatterns = [
    # Público (sin sesión)
    path("publico/salud/", publico.SaludView.as_view(), name="salud"),
    path("publico/config/", publico.ConfigView.as_view(), name="config"),
    # Acceso
    path("auth/login/", auth.LoginView.as_view(), name="login"),
    path("auth/google/", auth.GoogleView.as_view(), name="google"),
    path("auth/registro/", auth.RegistroView.as_view(), name="registro"),
    path("auth/reenviar-confirmacion/", auth.ReenviarConfirmacionView.as_view(), name="reenviar_confirmacion"),
    path("auth/recuperar/", auth.RecuperarView.as_view(), name="recuperar"),
    path("auth/cambiar-password/", auth.CambiarPasswordView.as_view(), name="cambiar_password"),
    path("auth/refrescar/", auth.RefrescarView.as_view(), name="refrescar"),
    path("auth/sesion/", auth.SesionView.as_view(), name="sesion"),
    path("auth/logout/", auth.LogoutView.as_view(), name="logout"),
    # Cuenta
    path("cuenta/", cuenta.CuentaView.as_view(), name="cuenta"),
    # Vehículos
    path("vehiculos/", vehiculos.VehiculosView.as_view(), name="vehiculos"),
    path("vehiculos/dispositivos/", vehiculos.AgregarDispositivoView.as_view(), name="agregar_dispositivo"),
    path("vehiculos/<int:pk>/", vehiculos.VehiculoDetalleView.as_view(), name="vehiculo"),
    path("vehiculos/<int:pk>/alertas/", vehiculos.VehiculoAlertasView.as_view(), name="alertas"),
    path("vehiculos/<int:pk>/metricas/", vehiculos.MetricasView.as_view(), name="metricas"),
    # Control del vehículo
    path("vehiculos/<int:pk>/control/", control.ControlView.as_view(), name="control"),
    path("vehiculos/<int:pk>/servicios/", control.MantenimientosView.as_view(), name="mantenimientos"),
    path("vehiculos/<int:pk>/servicios/nuevo/", control.MantenimientoNuevoView.as_view(), name="mantenimiento_nuevo"),
    path("vehiculos/<int:pk>/servicios/<int:reg>/", control.MantenimientoDetalleView.as_view(), name="mantenimiento"),
    path("vehiculos/<int:pk>/servicios/<int:reg>/eliminar/", control.MantenimientoEliminarView.as_view(), name="mantenimiento_eliminar"),
    path("vehiculos/<int:pk>/recargas/", control.RecargasView.as_view(), name="recargas"),
    path("vehiculos/<int:pk>/recargas/nueva/", control.RecargaNuevaView.as_view(), name="recarga_nueva"),
    path("vehiculos/<int:pk>/recargas/<int:reg>/", control.RecargaDetalleView.as_view(), name="recarga"),
    path("vehiculos/<int:pk>/recargas/<int:reg>/eliminar/", control.RecargaEliminarView.as_view(), name="recarga_eliminar"),
    path("vehiculos/<int:pk>/recordatorios/", control.RecordatoriosView.as_view(), name="recordatorios"),
    path("vehiculos/<int:pk>/recordatorios/nuevo/", control.RecordatorioNuevoView.as_view(), name="recordatorio_nuevo"),
    path("vehiculos/<int:pk>/recordatorios/sugeridos/", control.RecordatoriosSugeridosView.as_view(), name="recordatorios_sugeridos"),
    path("vehiculos/<int:pk>/recordatorios/<int:reg>/", control.RecordatorioDetalleView.as_view(), name="recordatorio"),
    path("vehiculos/<int:pk>/recordatorios/<int:reg>/eliminar/", control.RecordatorioEliminarView.as_view(), name="recordatorio_eliminar"),
    # Soporte
    path("soporte/tickets/", soporte.TicketsView.as_view(), name="tickets"),
    path("soporte/tickets/<int:pk>/", soporte.TicketDetalleView.as_view(), name="ticket"),
    path("soporte/tickets/<int:pk>/responder/", soporte.TicketResponderView.as_view(), name="ticket_responder"),
    path("soporte/tickets/<int:pk>/cerrar/", soporte.TicketCerrarView.as_view(), name="ticket_cerrar"),
    path("soporte/tickets/<int:pk>/calificar/", soporte.TicketCalificarView.as_view(), name="ticket_calificar"),
    # Notificaciones
    path("notificaciones/", notificaciones.NotificacionesView.as_view(), name="notificaciones"),
    path("notificaciones/contador/", notificaciones.ContadorView.as_view(), name="notificaciones_contador"),
    path("notificaciones/leer-todas/", notificaciones.MarcarTodasView.as_view(), name="notificaciones_todas"),
    path("notificaciones/<int:pk>/leida/", notificaciones.MarcarLeidaView.as_view(), name="notificacion_leida"),
    path("notificaciones/<int:pk>/eliminar/", notificaciones.EliminarView.as_view(), name="notificacion_eliminar"),
    # Cualquier otra ruta: JSON de "no encontrado" (nunca una página HTML)
    re_path(r"^.*$", RutaDesconocida.as_view(), name="desconocida"),
]
