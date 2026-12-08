"""Configuración, rotación y contenido privado del paquete de entrega."""

import logging
import os
import tempfile
import unittest
from logging.handlers import RotatingFileHandler
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from configuracion import Configuracion
from registro import configurar_logging
from tools.empaquetar import empaquetar


class TestEntrega(unittest.TestCase):
    def test_configuracion_segura_y_valores_invalidos(self):
        with patch.dict(os.environ, {"STORAGE_SECRET": "corta", "PORT": "70000",
                                     "SIM_VELOCIDAD": "nan"}):
            config = Configuracion.desde_entorno()
        self.assertGreaterEqual(len(config.storage_secret), 32)
        self.assertNotEqual(config.storage_secret, "corta")
        self.assertEqual(config.puerto, 8080)
        self.assertEqual(config.sim_velocidad, 1)

        secreto = "s" * 48
        with patch.dict(os.environ, {"STORAGE_SECRET": secreto, "PORT": "9090",
                                     "SIM_VELOCIDAD": "2.5"}):
            config = Configuracion.desde_entorno()
        self.assertEqual((config.storage_secret, config.puerto, config.sim_velocidad),
                         (secreto, 9090, 2.5))

    def test_logging_crea_archivo_rotativo(self):
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = configurar_logging(Path(carpeta))
            manejador = next(h for h in logging.getLogger().handlers
                             if isinstance(h, RotatingFileHandler)
                             and Path(h.baseFilename) == archivo)
            try:
                logging.getLogger("test_entrega").error("prueba de escritura")
                manejador.flush()
                self.assertIn("prueba de escritura", archivo.read_text(encoding="utf-8"))
                self.assertEqual(manejador.maxBytes, 1_000_000)
                self.assertEqual(manejador.backupCount, 3)
            finally:
                logging.getLogger().removeHandler(manejador)
                manejador.close()

    def test_zip_excluye_datos_y_entornos(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            for nombre in ("app.py", "requirements.txt", "docs/capturas/panel.png",
                           "data/invernadero.db", "data/logs/app.log", ".git/config",
                           ".venv/Scripts/python.exe", "ui/__pycache__/panel.pyc",
                           "dist/otro.zip", ".env"):
                ruta = raiz / nombre
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text("contenido")
            destino = empaquetar(raiz / "dist" / "EFDOO_Nombre.zip", raiz)
            with ZipFile(destino) as zipf:
                self.assertEqual(set(zipf.namelist()),
                                 {"app.py", "requirements.txt", "docs/capturas/panel.png"})


if __name__ == "__main__":
    unittest.main()
