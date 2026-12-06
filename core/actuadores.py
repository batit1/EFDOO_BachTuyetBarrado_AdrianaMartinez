"""Actuadores del invernadero (ventilación y riego).

Actuador es una clase abstracta. El resto del sistema solo usa su interfaz
(encender, apagar, efecto) sin saber si es ventilación o riego: polimorfismo.
"""
import time
from abc import ABC, abstractmethod
from enum import Enum

from core.excepciones import ActuadorAveriadoError


class EstadoActuador(Enum):
    APAGADO = "Apagado"
    ACTIVO = "Activo"
    AVERIADO = "Averiado"


class Actuador(ABC):
    NOMBRE = "Actuador"
    VARIABLE = ""  # variable que modifica: "temperatura", "humedad" o "luz"
    REQUIERE_HORARIO = False  # ¿solo puede funcionar dentro del horario configurado?
    PROGRAMABLE = False  # ¿se puede poner en marcha a horas fijas (programa de riego)?

    def __init__(self, id_actuador: str, zona_id: str):
        self._id = id_actuador
        self._zona_id = zona_id
        self._estado = EstadoActuador.APAGADO
        self._manual_hasta = 0.0  # instante hasta el que manda el usuario
        self._encendido_en = 0.0  # instante en que se encendió por última vez
        self._apagado_en = float("-inf")  # instante en que se apagó por última vez
        self._origen = "manual"  # quién lo fuerza: "manual" (usuario) o "programado"

    # --- Encapsulamiento: el estado solo cambia mediante métodos ---
    @property
    def id(self) -> str:
        return self._id

    @property
    def zona_id(self) -> str:
        return self._zona_id

    @property
    def estado(self) -> EstadoActuador:
        return self._estado

    @property
    def activo(self) -> bool:
        return self._estado is EstadoActuador.ACTIVO

    @property
    def tipo(self) -> str:
        return type(self).__name__

    @property
    def manual(self) -> bool:
        """¿Está bajo control manual? Se desactiva solo al pasar el tiempo."""
        return time.monotonic() < self._manual_hasta

    @property
    def origen(self) -> str:
        """Por qué está en marcha: manual, programado o automático."""
        return self._origen if self.manual else "automático"

    def forzar(self, segundos: float, origen: str = "manual") -> None:
        """Lo enciende por orden de un usuario o del programa, ignorando los automatismos."""
        self.encender()
        self._origen = origen
        self._manual_hasta = time.monotonic() + segundos

    def recien_activo(self, segundos: float) -> bool:
        """¿Está en marcha o lo estuvo hace menos de 'segundos'?"""
        return self.activo or time.monotonic() - self._apagado_en < segundos

    def encender(self) -> None:
        if self._estado is EstadoActuador.AVERIADO:
            raise ActuadorAveriadoError(f"{self.NOMBRE} {self._id} está averiado")
        if self._estado is not EstadoActuador.ACTIVO:
            self._encendido_en = time.monotonic()
        self._estado = EstadoActuador.ACTIVO

    @property
    def segundos_activo(self) -> float:
        """Tiempo que lleva encendido sin interrupción (0 si está apagado)."""
        return time.monotonic() - self._encendido_en if self.activo else 0.0

    def apagar(self) -> None:
        if self._estado is EstadoActuador.ACTIVO:
            self._apagado_en = time.monotonic()
        if self._estado is not EstadoActuador.AVERIADO:
            self._estado = EstadoActuador.APAGADO

    def averiar(self) -> None:
        self._estado = EstadoActuador.AVERIADO

    def reparar(self) -> None:
        self._estado = EstadoActuador.APAGADO

    @abstractmethod
    def efecto(self) -> float:
        """Cambio que provoca en cada ciclo sobre su variable (0 si no actúa)."""

    @abstractmethod
    def debe_activarse(self, valor: float, minimo: float, maximo: float) -> bool:
        """¿La lectura obliga a poner en marcha este actuador?"""

    @abstractmethod
    def debe_apagarse(self, valor: float, minimo: float, maximo: float, margen: float) -> bool:
        """¿La lectura ya permite apagarlo? (con margen: histéresis)"""


class Ventilacion(Actuador):
    NOMBRE = "Ventilación"
    VARIABLE = "temperatura"

    def efecto(self) -> float:
        return -0.4 if self.activo else 0.0

    def debe_activarse(self, valor, minimo, maximo):
        return valor > maximo

    def debe_apagarse(self, valor, minimo, maximo, margen):
        return valor <= maximo - margen


class Riego(Actuador):
    NOMBRE = "Riego"
    VARIABLE = "humedad"
    PROGRAMABLE = True

    def efecto(self) -> float:
        return 2.0 if self.activo else 0.0

    def debe_activarse(self, valor, minimo, maximo):
        return valor < minimo

    def debe_apagarse(self, valor, minimo, maximo, margen):
        return valor >= minimo + margen


class Iluminacion(Actuador):
    """Lámparas de apoyo: suman luz cuando falta y solo dentro del horario."""
    NOMBRE = "Iluminación"
    VARIABLE = "luz"
    REQUIERE_HORARIO = True
    POTENCIA_LUX = 12000.0

    def efecto(self) -> float:
        return self.POTENCIA_LUX if self.activo else 0.0

    def debe_activarse(self, valor, minimo, maximo):
        return valor < minimo

    def debe_apagarse(self, valor, minimo, maximo, margen):
        # El margen debe ser mayor que la potencia de la lámpara; si no,
        # al apagarla la lectura volvería a bajar del mínimo y parpadearía.
        return valor >= minimo + margen
