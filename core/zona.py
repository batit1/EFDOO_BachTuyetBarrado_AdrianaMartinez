"""Zona del invernadero: agrupa un cultivo, sus sensores y sus actuadores."""
from core.actuadores import Actuador
from core.cultivo import PerfilCultivo
from core.sensores import Sensor


class Zona:
    def __init__(self, id_zona: str, nombre: str, perfil: PerfilCultivo):
        self._id = id_zona
        self._nombre = nombre
        self._perfil = perfil
        self._sensores = {}  # variable -> Sensor
        self._actuadores = {}  # variable -> Actuador

    @property
    def id(self) -> str:
        return self._id

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def perfil(self) -> PerfilCultivo:
        return self._perfil

    @property
    def sensores(self) -> list:
        return list(self._sensores.values())

    @property
    def actuadores(self) -> list:
        return list(self._actuadores.values())

    def anadir_sensor(self, sensor: Sensor) -> None:
        self._sensores[sensor.VARIABLE] = sensor

    def anadir_actuador(self, actuador: Actuador) -> None:
        self._actuadores[actuador.VARIABLE] = actuador

    def lectura(self, variable: str):
        sensor = self._sensores.get(variable)
        return sensor.valor if sensor else None

    @property
    def incidencias(self) -> list:
        """Lista de problemas actuales, p. ej. ['Temperatura alta']."""
        problemas = []
        for variable in self._sensores:
            valor = self.lectura(variable)
            if valor is None:
                continue
            minimo, maximo = self._perfil.rango(variable)
            if valor > maximo:
                problemas.append(f"{variable.capitalize()} alta")
            elif valor < minimo:
                problemas.append(f"{variable.capitalize()} baja")
        return problemas

    @property
    def estado(self) -> str:
        problemas = self.incidencias
        return ", ".join(problemas) if problemas else "Normal"

    def aplicar_automatismos(self) -> None:
        """Enciende o apaga cada actuador según la última lectura (con histéresis)."""
        for variable, actuador in self._actuadores.items():
            if actuador.manual:
                continue  # manda el usuario mientras dure el control manual
            valor = self.lectura(variable)
            if valor is None:
                continue
            minimo, maximo = self._perfil.rango(variable)
            if not actuador.activo and actuador.debe_activarse(valor, minimo, maximo):
                actuador.encender()
            elif actuador.activo and actuador.debe_apagarse(
                valor, minimo, maximo, self._perfil.margen
            ):
                actuador.apagar()