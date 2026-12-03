"""Actuadores del invernadero (ventilación y riego).

Actuador es una clase abstracta. El resto del sistema solo usa su interfaz
(encender, apagar, efecto) sin saber si es ventilación o riego: polimorfismo.
"""
from abc import ABC, abstractmethod
from enum import Enum

from core.excepciones import ActuadorAveriadoError


class EstadoActuador(Enum):
    APAGADO = "Apagado"
    ACTIVO = "Activo"
    AVERIADO = "Averiado"


class Actuador(ABC):
    NOMBRE = "Actuador"
    VARIABLE = ""  # variable que modifica: "temperatura" o "humedad"

    def __init__(self, id_actuador: str, zona_id: str):
        self._id = id_actuador
        self._zona_id = zona_id
        self._estado = EstadoActuador.APAGADO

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

    def encender(self) -> None:
        if self._estado is EstadoActuador.AVERIADO:
            raise ActuadorAveriadoError(f"{self.NOMBRE} {self._id} está averiado")
        self._estado = EstadoActuador.ACTIVO

    def apagar(self) -> None:
        if self._estado is not EstadoActuador.AVERIADO:
            self._estado = EstadoActuador.APAGADO

    def averiar(self) -> None:
        self._estado = EstadoActuador.AVERIADO

    def reparar(self) -> None:
        self._estado = EstadoActuador.APAGADO

    @abstractmethod
    def efecto(self) -> float:
        """Cambio que provoca en cada ciclo sobre su variable (0 si no actúa)."""


class Ventilacion(Actuador):
    NOMBRE = "Ventilación"
    VARIABLE = "temperatura"

    def efecto(self) -> float:
        return -1.0 if self.activo else 0.0


class Riego(Actuador):
    NOMBRE = "Riego"
    VARIABLE = "humedad"

    def efecto(self) -> float:
        return 2.0 if self.activo else 0.0