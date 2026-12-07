from unittest.mock import patch

from core.excepciones import CredencialesInvalidasError
from core.invernadero import Invernadero, MAX_ZONAS_HUERTO
from tests.base import ConBaseDatos


class TestFachadaUX(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.inv = Invernadero()
        self.ana = self.inv.registrar("ana", "secreto1")

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def test_capacidad_por_huerto_y_recuperacion_al_eliminar(self):
        self.assertEqual(self.inv.capacidad_zonas("ana"), {
            "actuales": 0, "maximo": MAX_ZONAS_HUERTO, "puede_anadir": True, "motivo": ""})
        self.assertEqual(self.inv.capacidad_zonas("admin")["actuales"], 5)
        for i in range(MAX_ZONAS_HUERTO):
            ultima = self.inv.anadir_zona(self.ana, f"Zona {i}", "Tomate")
        llena = self.inv.capacidad_zonas("ana")
        self.assertFalse(llena["puede_anadir"])
        self.assertTrue(llena["motivo"])
        self.inv.eliminar_zona(self.ana, ultima)
        self.assertTrue(self.inv.capacidad_zonas("ana")["puede_anadir"])
        self.assertEqual(self.inv.capacidad_zonas("admin")["actuales"], 5)

    def test_capacidad_tiene_en_cuenta_el_limite_global(self):
        with patch("core.invernadero.MAX_ZONAS_TOTAL", 5):
            capacidad = self.inv.capacidad_zonas("ana")
            self.assertEqual(capacidad["actuales"], 0)
            self.assertFalse(capacidad["puede_anadir"])
            self.assertIn("sistema", capacidad["motivo"])

    def test_validacion_normaliza_y_acepta_los_limites(self):
        for nombre in (" ANA_9 ", "abc", "a" * 20):
            self.assertEqual(self.inv.validar_registro(nombre, "123456"), {})

    def test_validacion_informa_por_campo_sin_crear_usuarios(self):
        for nombre in (None, "", "ab", "a" * 21, "con espacios", "ábc", "<svg>"):
            self.assertIn("nombre", self.inv.validar_registro(nombre, "123456"))
        for password in (None, "", "12345"):
            self.assertIn("password", self.inv.validar_registro("nuevo", password))
        self.assertEqual(set(self.inv.validar_registro("", "")), {"nombre", "password"})
        self.assertEqual(self.inv.validar_registro("nuevo", "secreto1"), {})
        with self.assertRaises(CredencialesInvalidasError):
            self.inv.autenticar("nuevo", "secreto1")
