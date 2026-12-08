"""Utilidades comunes a los tests: base de datos en memoria y reloj falso."""
import unittest
from datetime import datetime, timedelta

from db.repositorio import Repositorio


class ConBaseDatos(unittest.TestCase):
    """Cada test arranca con una base de datos SQLite en memoria vacía."""

    def setUp(self):
        Repositorio.reiniciar()
        self.repo = Repositorio.instancia(":memory:")

    def tearDown(self):
        Repositorio.reiniciar()


class Reloj:
    """Reloj controlable: permite simular cualquier hora del día."""

    def __init__(self, año=2026, mes=12, dia=5, hora=12, minuto=0):
        self.ahora = datetime(año, mes, dia, hora, minuto)

    def poner(self, hora, minuto=0):
        self.ahora = self.ahora.replace(hour=hora, minute=minuto)

    def __call__(self):
        return self.ahora

    def avanzar(self, segundos):
        self.ahora += timedelta(seconds=segundos)
