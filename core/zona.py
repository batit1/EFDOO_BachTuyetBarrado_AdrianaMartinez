"""Zona del invernadero: agrupa un cultivo, sus sensores y sus actuadores."""
from core.actuadores import Actuador, EstadoActuador
from core.cultivo import PerfilCultivo
from core.sensores import Sensor


GRACIA_LUZ_S = 5  # segundos que se da a la lámpara para subir la luz antes de alarmar


class Zona:
    def __init__(self, id_zona: str, nombre: str, perfil: PerfilCultivo):
        self._id = id_zona
        self._nombre = nombre
        self._perfil = perfil
        self._sensores = {}  # variable -> Sensor
        self._actuadores = {}  # variable -> Actuador
        self._horario = None  # GestorHorario (lo asigna el invernadero)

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

    def asignar_horario(self, horario) -> None:
        self._horario = horario

    def en_horario(self) -> bool:
        """¿Está permitido iluminar ahora? Sin horario asignado, siempre."""
        return self._horario is None or self._horario.en_horario()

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
            elif valor < minimo and (variable != "luz" or self._falta_luz_inesperada()):
                problemas.append(f"{variable.capitalize()} baja")
        return problemas

    def _falta_luz_inesperada(self) -> bool:
        """La poca luz solo es un problema si la iluminación no puede remediarla.

        Fuera del horario la oscuridad es esperada. Dentro del horario, se da
        unos segundos a la lámpara para actuar; si no hay lámpara, está
        averiada o sigue sin bastar, entonces sí es una incidencia.
        """
        if not self.en_horario():
            return False
        lampara = self._actuadores.get("luz")
        if lampara is None or lampara.estado is EstadoActuador.AVERIADO:
            return True
        return lampara.activo and lampara.segundos_activo >= GRACIA_LUZ_S

    @property
    def estado(self) -> str:
        problemas = self.incidencias
        return ", ".join(problemas) if problemas else "Normal"

    def aplicar_automatismos(self) -> None:
        """Enciende o apaga cada actuador según la última lectura (con histéresis)."""
        for variable, actuador in self._actuadores.items():
            if actuador.REQUIERE_HORARIO and not self.en_horario():
                actuador.apagar()  # fuera del horario configurado no se enciende
                continue
            if actuador.manual:
                continue  # manda el usuario mientras dure el control manual
            valor = self.lectura(variable)
            if valor is None:
                continue
            minimo, maximo = self._perfil.rango(variable)
            if not actuador.activo and actuador.debe_activarse(valor, minimo, maximo):
                actuador.encender()
            elif actuador.activo and actuador.debe_apagarse(
                valor, minimo, maximo, self._perfil.margen_de(variable)
            ):
                actuador.apagar()