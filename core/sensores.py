"""Sensores simulados del invernadero.

Sensor es una clase abstracta: define qué debe saber hacer cualquier sensor
(abstracción) y cada subclase concreta decide cómo genera su lectura
(herencia + polimorfismo).
"""
import math
import random
import time
from abc import ABC, abstractmethod

from core.excepciones import LecturaInvalidaError


class Sensor(ABC):
    UNIDAD = ""
    # Valores físicamente posibles. Fuera de este rango la lectura es inválida.
    RANGO_FISICO = (float("-inf"), float("inf"))
    # Duración en segundos de un "día" simulado, para ver ciclos en la demo.
    PERIODO_S = 120

    def __init__(self, id_sensor: str, zona_id: str):
        self._id = id_sensor
        self._zona_id = zona_id
        self._valor = None
        self._perturbacion = 0.0  # empuje manual para las demos

    # --- Encapsulamiento: solo lectura desde fuera ---
    @property
    def id(self) -> str:
        return self._id

    @property
    def zona_id(self) -> str:
        return self._zona_id

    @property
    def valor(self):
        return self._valor

    @property
    def unidad(self) -> str:
        return self.UNIDAD

    @property
    def tipo(self) -> str:
        return type(self).__name__

    # --- Simulación ---
    def forzar(self, delta: float) -> None:
        """Suma una perturbación a las lecturas (botón de simulación)."""
        self._perturbacion = delta

    def _ciclo(self) -> float:
        """Onda entre -1 y 1 que simula el ciclo día-noche."""
        return math.sin(2 * math.pi * time.time() / self.PERIODO_S)

    @abstractmethod
    def _generar_base(self) -> float:
        """Cada sensor concreto define cómo se genera su lectura."""

    # --- Validación ---
    def validar(self, valor: float) -> float:
        minimo, maximo = self.RANGO_FISICO
        if not (minimo <= valor <= maximo):
            raise LecturaInvalidaError(
                f"{self.tipo} {self._id}: {valor} {self.UNIDAD} fuera del "
                f"rango físico [{minimo}, {maximo}]"
            )
        return valor

    def leer(self) -> float:
        """Genera, valida y guarda una lectura. Puede lanzar LecturaInvalidaError."""
        bruto = round(self._generar_base() + self._perturbacion, 1)
        self._valor = self.validar(bruto)
        return self._valor


class SensorTemperatura(Sensor):
    UNIDAD = "°C"
    RANGO_FISICO = (-20.0, 60.0)

    def _generar_base(self) -> float:
        return 24 + 4 * self._ciclo() + random.gauss(0, 0.3)


class SensorHumedad(Sensor):
    UNIDAD = "%"
    RANGO_FISICO = (0.0, 100.0)

    def _generar_base(self) -> float:
        return 65 + 5 * self._ciclo() + random.gauss(0, 0.8)