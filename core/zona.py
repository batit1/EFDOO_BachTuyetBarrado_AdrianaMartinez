"""Zona del invernadero: agrupa un cultivo, sus sensores y sus actuadores."""
from core.actuadores import Actuador, EstadoActuador
from core.cultivo import PerfilCultivo
from core.sensores import Sensor


GRACIA_LUZ_S = 5  # segundos que se da a la lámpara para subir la luz antes de alarmar
GRACIA_RIEGO_S = 15  # tras regar, la humedad alta no se considera incidencia


class Zona:
    def __init__(self, id_zona: str, nombre: str, perfil: PerfilCultivo, huerto: str = ""):
        self._id = id_zona
        self._huerto = huerto  # usuario al que pertenece la zona
        self._nombre = nombre
        self._perfil = perfil
        self._sensores = {}  # variable -> Sensor
        self._actuadores = {}  # variable -> Actuador
        self._horario = None  # GestorHorario (lo asigna el invernadero)
        self._programa_riego = None  # ProgramaRiego (lo asigna el invernadero)

    @property
    def id(self) -> str:
        return self._id

    @property
    def huerto(self) -> str:
        return self._huerto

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

    def asignar_programa_riego(self, programa) -> None:
        self._programa_riego = programa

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
                if variable == "humedad" and self._regando_o_recien_regado():
                    continue  # la humedad sube al regar: es esperado, no una incidencia
                problemas.append(f"{variable.capitalize()} alta")
            elif valor < minimo and (variable != "luz" or self._falta_luz_inesperada()):
                problemas.append(f"{variable.capitalize()} baja")
        return problemas

    def _regando_o_recien_regado(self) -> bool:
        riego = self._actuadores.get("humedad")
        return riego is not None and riego.recien_activo(GRACIA_RIEGO_S)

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
        if lampara.manual and not lampara.activo:
            return True
        return lampara.activo and lampara.segundos_activo >= GRACIA_LUZ_S

    @property
    def estado(self) -> str:
        problemas = self.incidencias
        return ", ".join(problemas) if problemas else "Normal"

    def aplicar_automatismos(self) -> None:
        """Enciende o apaga cada actuador según la última lectura (con histéresis)."""
        for variable, actuador in self._actuadores.items():
            if actuador.estado is EstadoActuador.AVERIADO:
                continue  # una avería no impide controlar los otros dispositivos
            if actuador.manual:
                actuador.aplicar_orden_manual()
                continue
            if actuador.REQUIERE_HORARIO and not self.en_horario():
                actuador.apagar()  # fuera del horario configurado no se enciende
                continue
            if (actuador.PROGRAMABLE and self._programa_riego is not None
                    and self._programa_riego.toca(self._id)):
                actuador.forzar(self._programa_riego.duracion_s, "programado")
                continue
            if actuador.programado:
                continue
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
