"""La UI resuelve la identidad por la fachada y descarta las sesiones antiguas."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.invernadero import Invernadero
from tests.base import ConBaseDatos


class TestSesion(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.inv = Invernadero()
        self.usuario = self.inv.registrar("ana", "secreto1")
        self.datos = {}
        self.navegar = Mock()
        nicegui = SimpleNamespace(app=SimpleNamespace(storage=SimpleNamespace(user=self.datos)),
                                  ui=SimpleNamespace(navigate=SimpleNamespace(to=self.navegar)))
        ruta = Path(__file__).resolve().parents[1] / "ui" / "sesion.py"
        spec = importlib.util.spec_from_file_location("sesion_aislada", ruta)
        self.sesion = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"nicegui": nicegui,
                                    "ui.contexto": SimpleNamespace(invernadero=self.inv)}):
            spec.loader.exec_module(self.sesion)

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def test_sesion_antigua_no_da_acceso(self):
        self.datos.update(nombre="ana", rol="Administrador", huerto="luis")
        self.assertIsNone(self.sesion.exigir_sesion())
        self.navegar.assert_called_once_with("/login")

    def test_inicio_no_guarda_huerto_ni_rol(self):
        self.datos.update(nombre="otro", rol="Visitante", huerto="otro", oscuro=True)
        self.sesion.iniciar_sesion(self.usuario)
        self.assertEqual(self.datos, {"usuario_v2": "ana", "oscuro": True})
        self.datos["huerto"] = "luis"
        self.assertEqual(self.sesion.usuario_actual().huerto, "ana")

    def test_cuenta_inexistente_no_reconstruye_usuario(self):
        self.datos["usuario_v2"] = "inexistente"
        self.assertIsNone(self.sesion.usuario_actual())

    def test_cerrar_sesion_conserva_tema(self):
        self.datos.update(usuario_v2="ana", nombre="antiguo", rol="Visitante", huerto="otro", oscuro=True)
        self.sesion.cerrar_sesion()
        self.assertEqual(self.datos, {"oscuro": True})
        self.navegar.assert_called_once_with("/login")
