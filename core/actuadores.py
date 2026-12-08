"""Actuadores polimórficos con control temporal y estados protegidos por RLock."""
import math
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from enum import Enum
from threading import RLock

from core.excepciones import ActuadorAveriadoError, ConfiguracionInvalidaError


class EstadoActuador(Enum):
    APAGADO = "Apagado"
    ACTIVO = "Activo"
    AVERIADO = "Averiado"


class Actuador(ABC):
    NOMBRE = "Actuador"
    VARIABLE = ""
    REQUIERE_HORARIO = False
    PROGRAMABLE = False

    def __init__(self, id_actuador: str, zona_id: str, reloj=datetime.now):
        self._id, self._zona_id = id_actuador, zona_id
        self._reloj = reloj
        self._candado = RLock()
        self._estado = EstadoActuador.APAGADO
        self._manual_hasta = None
        self._orden_manual = False
        self._programado_hasta = None
        self._encendido_en = None
        self._apagado_en = None

    @property
    def id(self): return self._id

    @property
    def zona_id(self): return self._zona_id

    @property
    def tipo(self): return type(self).__name__

    @property
    def estado(self):
        with self._candado:
            return self._estado

    @property
    def activo(self):
        return self.estado is EstadoActuador.ACTIVO

    @property
    def manual(self):
        with self._candado:
            return self._manual_hasta is not None and self._reloj() < self._manual_hasta

    @property
    def modo(self): return "MANUAL" if self.manual else "AUTO"

    @property
    def caduca(self):
        with self._candado:
            return self._manual_hasta if self.manual else None

    @property
    def programado(self):
        with self._candado:
            return self._programado_hasta is not None and self._reloj() < self._programado_hasta

    @property
    def origen(self):
        return "manual" if self.manual else ("programado" if self.programado else "automático")

    def cambiar_modo(self, modo, encendido=False, segundos=300):
        if modo not in ("MANUAL", "AUTO"):
            raise ConfiguracionInvalidaError("El modo debe ser MANUAL o AUTO")
        if not isinstance(encendido, bool):
            raise ConfiguracionInvalidaError("La orden debe ser encendido o apagado")
        if modo == "MANUAL":
            try:
                duracion = float(segundos)
            except (TypeError, ValueError) as error:
                raise ConfiguracionInvalidaError("Indica una duración válida") from error
            if not math.isfinite(duracion) or not 1 <= duracion <= 86400:
                raise ConfiguracionInvalidaError("La duración debe estar entre 1 y 86400 segundos")
        with self._candado:
            if modo == "MANUAL" and self._estado is EstadoActuador.AVERIADO:
                raise ActuadorAveriadoError(f"{self.NOMBRE} {self.id} está averiado")
            self._manual_hasta = self._reloj() + timedelta(seconds=duracion) if modo == "MANUAL" else None
            self._programado_hasta = None
            self._orden_manual = encendido
            if modo == "MANUAL":
                self.encender() if encendido else self.apagar()

    def caducar_manual(self):
        """Devuelve True una vez por caducidad; el simulador persiste y audita el cambio."""
        with self._candado:
            if self._manual_hasta is not None and self._reloj() >= self._manual_hasta:
                self._manual_hasta = None
                return True
            return False

    def aplicar_orden_manual(self):
        with self._candado:
            if self.manual:
                self.encender() if self._orden_manual else self.apagar()

    def forzar(self, segundos: float, origen: str = "manual"):
        if origen == "manual":
            self.cambiar_modo("MANUAL", True, segundos)
        elif origen == "programado":
            with self._candado:
                if not self.manual:
                    self.encender()
                    self._programado_hasta = self._reloj() + timedelta(seconds=segundos)
        else:
            raise ConfiguracionInvalidaError("Origen de control desconocido")

    def recien_activo(self, segundos: float):
        with self._candado:
            return self.activo or (self._apagado_en is not None and
                                  (self._reloj() - self._apagado_en).total_seconds() < segundos)

    def encender(self):
        with self._candado:
            if self._estado is EstadoActuador.AVERIADO:
                raise ActuadorAveriadoError(f"{self.NOMBRE} {self.id} está averiado")
            if not self.activo:
                self._encendido_en = self._reloj()
            self._estado = EstadoActuador.ACTIVO

    @property
    def segundos_activo(self):
        with self._candado:
            return (self._reloj() - self._encendido_en).total_seconds() if self.activo else 0

    def apagar(self):
        with self._candado:
            if self.activo:
                self._apagado_en = self._reloj()
            if self._estado is not EstadoActuador.AVERIADO:
                self._estado = EstadoActuador.APAGADO

    def averiar(self):
        with self._candado:
            self._apagado_en = self._reloj() if self.activo else self._apagado_en
            self._estado = EstadoActuador.AVERIADO
            self._programado_hasta = None

    def reparar(self):
        with self._candado:
            self._estado = EstadoActuador.APAGADO

    @abstractmethod
    def efecto(self) -> float: ...

    @abstractmethod
    def debe_activarse(self, valor, minimo, maximo) -> bool: ...

    @abstractmethod
    def debe_apagarse(self, valor, minimo, maximo, margen) -> bool: ...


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
