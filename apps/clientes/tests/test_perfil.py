from django.test import TestCase

from apps.clientes.services.clientes import guardar_perfil
from apps.portal.customer.forms import AjustesForm
from apps.usuarios.tests.utiles import crear_cliente


class GuardarPerfilTests(TestCase):
    def test_sincroniza_la_cuenta(self):
        usuario = crear_cliente()
        cliente = usuario.cliente
        formulario = AjustesForm(
            {
                "nombres": "Carlota", "apellidos": "Ruiz", "telefono": "70001111",
                "unidad_distancia": "MI", "unidad_volumen": "GAL", "notificar_correo": "",
            },
            instance=cliente,
        )
        self.assertTrue(formulario.is_valid(), formulario.errors.as_json())
        guardar_perfil(formulario)
        cliente.refresh_from_db()
        usuario.refresh_from_db()
        self.assertEqual((cliente.nombres, cliente.unidad_distancia, cliente.unidad_volumen), ("Carlota", "MI", "GAL"))
        self.assertFalse(cliente.notificar_correo)
        self.assertEqual((usuario.nombres, usuario.apellidos, usuario.telefono), ("Carlota", "Ruiz", "70001111"))

    def test_telefono_invalido(self):
        formulario = AjustesForm(
            {"nombres": "Carla", "apellidos": "Pérez", "telefono": "abc", "unidad_distancia": "KM", "unidad_volumen": "L"},
            instance=crear_cliente().cliente,
        )
        self.assertFalse(formulario.is_valid())
        self.assertIn("telefono", formulario.errors)
