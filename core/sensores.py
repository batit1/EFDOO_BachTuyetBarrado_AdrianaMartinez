"""Sensores simulados del invernadero.

Sensor es una clase abstracta: define qué debe saber hacer cualquier sensor
(abstracción) y cada subclase concreta decide cómo genera su lectura
(herencia + polimorfismo).
"""
import math
import random
import time
from datetime import datetime
from abc import ABC, abstractmethod
from threading import Lock

from core.excepciones import LecturaInvalidaError


class Sensor(ABC):
    UNIDAD = ""
    VARIABLE = ""  # magnitud que mide: "temperatura", "humedad" o "luz"
    # Valores físicamente posibles. Fuera de este rango la lectura es inválida.
    RANGO_FISICO = (float("-inf"), float("inf"))
    # Duración en segundos de un "día" simulado, para ver ciclos en la demo.
    PERIODO_S = 120
    # Cambio máximo de la perturbación simulada por lectura (según la escala de la variable).
    PASO_MAX = 1.0

    def __init__(self, id_sensor: str, zona_id: str, base: float):
        self._id = id_sensor
        self._zona_id = zona_id
        self._base = base  # valor típico de la zona (según su cultivo)
        self._valor = None
        self._perturbacion = 0.0
        self._objetivo_perturbacion = 0.0
        self._candado_simulacion = Lock()
        self._efecto = 0.0  # efecto acumulado de los actuadores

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
    def forzar(self, delta: float, *, gradual: bool = False) -> None:
        """Fija el incremento simulado, de golpe o por pasos."""
        with self._candado_simulacion:
            self._objetivo_perturbacion = delta
            if not gradual:
                self._perturbacion = delta

    def aplicar_efecto(self, delta: float) -> None:
        """Un actuador activo empuja la lectura en cada ciclo."""
        self._efecto += delta

    def relajar(self, factor: float = 0.9) -> None:
        """El efecto de los actuadores se va disipando con el tiempo."""
        self._efecto *= factor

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
        with self._candado_simulacion:
            diferencia = self._objetivo_perturbacion - self._perturbacion
            self._perturbacion += max(-self.PASO_MAX, min(self.PASO_MAX, diferencia))
            perturbacion = self._perturbacion

        bruto = round(self._generar_base() + perturbacion + self._efecto, 1)
        self._valor = self.validar(bruto)
        return self._valor


class SensorTemperatura(Sensor):
    UNIDAD = "°C"
    VARIABLE = "temperatura"
    RANGO_FISICO = (-20.0, 60.0)

    def _generar_base(self) -> float:
        return self._base + 1.5 * self._ciclo() + random.gauss(0, 0.2)


class SensorHumedad(Sensor):
    UNIDAD = "%"
    VARIABLE = "humedad"
    RANGO_FISICO = (0.0, 100.0)

    def _generar_base(self) -> float:
        # La humedad baja un poco cuando la temperatura sube
        return self._base - 2.0 * self._ciclo() + random.gauss(0, 0.5)


class SensorLuz(Sensor):
    """Luz en lux. Sigue la luz natural del día real (hora del reloj).

    A diferencia de la temperatura, la lámpara actúa al instante: su efecto
    no se acumula, se suma a la lectura mientras está encendida.
    """
    UNIDAD = "lux"
    VARIABLE = "luz"
    RANGO_FISICO = (0.0, 120000.0)
    PASO_MAX = 1500.0  # la simulación de luz se mueve en miles de lux
    AMANECER = 7.0  # hora a la que sale el sol
    ATARDECER = 19.0  # hora a la que se pone

    def __init__(self, id_sensor: str, zona_id: str, base: float, reloj=datetime.now):
        super().__init__(id_sensor, zona_id, base)  # base = luz natural máxima del mediodía
        self._reloj = reloj  # se puede sustituir para probar a cualquier hora

    def luz_natural(self) -> float:
        ahora = self._reloj()
        hora = ahora.hour + ahora.minute / 60 + ahora.second / 3600
        if not (self.AMANECER <= hora <= self.ATARDECER):
            return 0.0
        fraccion = (hora - self.AMANECER) / (self.ATARDECER - self.AMANECER)
        return self._base * math.sin(math.pi * fraccion)

    def relajar(self, factor: float = 0.9) -> None:
        self._efecto = 0.0  # la luz artificial no deja "eco": desaparece al apagarla

    def _generar_base(self) -> float:
        natural = self.luz_natural()
        return natural + (random.gauss(0, 0.01 * self._base) if natural > 0 else 0.0)

    def validar(self, valor: float) -> float:
        # La luz no puede ser negativa: una sombra total se queda en 0 lux.
        return super().validar(float(round(max(0.0, valor))))
