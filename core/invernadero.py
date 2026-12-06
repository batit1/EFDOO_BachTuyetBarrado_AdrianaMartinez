"""Montaje del invernadero.

- ConstructorZona (patrón Builder): construye una zona paso a paso.
- Invernadero (patrón Facade): punto de entrada único para la interfaz.
  La UI solo habla con esta clase y no necesita conocer sensores, hilos,
  alarmas ni base de datos.
"""
from auth.usuarios import CONFIGURAR, ServicioAuth, Usuario
from core import eventos
from core.actuadores import Iluminacion, Riego, Ventilacion
from core.alarma import GestorAlarmas
from core.cultivo import FRESA, LECHUGA, PIMIENTO, TOMATE, ZANAHORIA, PerfilCultivo
from core.horario import GestorHorario
from core.programacion import ProgramaRiego
from core.sensores import SensorHumedad, SensorLuz, SensorTemperatura
from core.simulador import Simulador
from core.zona import Zona
from db.repositorio import Repositorio


class ConstructorZona:
    """Builder: cada método devuelve self para encadenar las llamadas."""

    def __init__(self, id_zona: str, nombre: str):
        self._id = id_zona
        self._nombre = nombre
        self._perfil = None
        self._sensores = []
        self._actuadores = []

    def cultivo(self, perfil: PerfilCultivo) -> "ConstructorZona":
        self._perfil = perfil
        return self

    def sensor_temperatura(self, base: float) -> "ConstructorZona":
        self._sensores.append(SensorTemperatura(f"T-{self._id}", self._id, base))
        return self

    def sensor_humedad(self, base: float) -> "ConstructorZona":
        self._sensores.append(SensorHumedad(f"H-{self._id}", self._id, base))
        return self

    def sensor_luz(self, pico: float) -> "ConstructorZona":
        self._sensores.append(SensorLuz(f"L-{self._id}", self._id, pico))
        return self

    def iluminacion(self) -> "ConstructorZona":
        self._actuadores.append(Iluminacion(f"I-{self._id}", self._id))
        return self

    def ventilacion(self) -> "ConstructorZona":
        self._actuadores.append(Ventilacion(f"V-{self._id}", self._id))
        return self

    def riego(self) -> "ConstructorZona":
        self._actuadores.append(Riego(f"R-{self._id}", self._id))
        return self

    def construir(self) -> Zona:
        if self._perfil is None:
            raise ValueError(f"La zona '{self._nombre}' necesita un cultivo")
        zona = Zona(self._id, self._nombre, self._perfil)
        for sensor in self._sensores:
            zona.anadir_sensor(sensor)
        for actuador in self._actuadores:
            zona.anadir_actuador(actuador)
        return zona


def zonas_por_defecto() -> list:
    return [
        ConstructorZona("z1", "Tomates").cultivo(TOMATE)
        .sensor_temperatura(23).sensor_humedad(70).sensor_luz(30000)
        .ventilacion().riego().iluminacion().construir(),
        ConstructorZona("z2", "Lechugas").cultivo(LECHUGA)
        .sensor_temperatura(17).sensor_humedad(80).sensor_luz(20000)
        .ventilacion().riego().iluminacion().construir(),
        ConstructorZona("z3", "Zanahorias").cultivo(ZANAHORIA)
        .sensor_temperatura(19).sensor_humedad(70).sensor_luz(24000)
        .ventilacion().riego().iluminacion().construir(),
        ConstructorZona("z4", "Pimientos").cultivo(PIMIENTO)
        .sensor_temperatura(25).sensor_humedad(68).sensor_luz(32000)
        .ventilacion().riego().iluminacion().construir(),
        ConstructorZona("z5", "Fresas").cultivo(FRESA)
        .sensor_temperatura(20).sensor_humedad(75).sensor_luz(26000)
        .ventilacion().riego().iluminacion().construir(),
    ]


class Invernadero:
    def __init__(self, intervalo: float = 1.0, ruta_bd=None):
        self._repo = Repositorio.instancia(ruta_bd)
        self._auth = ServicioAuth()
        self._auth.sembrar_usuarios()
        self._bus = eventos.BusEventos()
        self._gestor = GestorAlarmas(self._bus)
        self._horario = GestorHorario()
        self._programa_riego = ProgramaRiego()
        self._zonas = zonas_por_defecto()
        for zona in self._zonas:
            zona.asignar_horario(self._horario)
            zona.asignar_programa_riego(self._programa_riego)
        self._simulador = Simulador(self._zonas, self._bus, self._gestor, intervalo)

    # --- Ciclo de vida ---
    def iniciar(self) -> None:
        self._simulador.iniciar()

    def detener(self) -> None:
        self._simulador.detener()

    # --- Usuarios ---
    def autenticar(self, nombre: str, password: str) -> Usuario:
        return self._auth.autenticar(nombre, password)

    # --- Consulta ---
    def instantanea(self) -> list:
        return self._simulador.instantanea()

    def nombre_zona(self, zona_id: str) -> str:
        return next((z.nombre for z in self._zonas if z.id == zona_id), zona_id)

    def alarmas(self, solo_abiertas: bool = False, limite: int = 100) -> list:
        filas = self._repo.listar_alarmas(solo_abiertas, limite)
        for fila in filas:
            fila["zona"] = self.nombre_zona(fila["zona_id"])
        return filas

    def eventos(self, limite: int = 100) -> list:
        return self._repo.listar_eventos(limite)

    def horario_iluminacion(self) -> dict:
        h = self._horario.horario
        return {"inicio": f"{h.inicio:%H:%M}", "fin": f"{h.fin:%H:%M}",
                "en_horario": self._horario.en_horario()}

    def programa_riego(self) -> dict:
        return {"horas": ", ".join(self._programa_riego.horas),
                "duracion": self._programa_riego.duracion_s}

    # --- Posiciones de las zonas en el plano (se guardan en SQLite) ---
    def posiciones_zonas(self) -> dict:
        posiciones = {}
        for clave, valor in self._repo.listar_config("pos_").items():
            try:
                x, y = valor.split(",")
                posiciones[clave[4:]] = (float(x), float(y))
            except ValueError:
                continue  # dato corrupto: se usa la posición por defecto
        return posiciones

    def mover_zona(self, usuario: Usuario, zona_id: str, x: float, y: float) -> None:
        usuario.exigir(CONFIGURAR)
        if zona_id not in {z.id for z in self._zonas}:
            raise ValueError(f"Zona desconocida: {zona_id}")
        self._repo.guardar_config(f"pos_{zona_id}", f"{float(x):.0f},{float(y):.0f}")
        self._repo.registrar_evento(
            usuario.nombre, "Mover zona", f"{self.nombre_zona(zona_id)}: {float(x):.0f}, {float(y):.0f}")

    def restablecer_posiciones(self, usuario: Usuario) -> None:
        usuario.exigir(CONFIGURAR)
        self._repo.borrar_config("pos_")
        self._repo.registrar_evento(usuario.nombre, "Restablecer plano", "")

    def lecturas(self, zona_id: str, variable: str, n: int = 60) -> list:
        return self._repo.ultimas_lecturas(zona_id, variable, n)

    # --- Acciones (cada una comprueba el permiso del usuario) ---
    def reconocer_alarma(self, id_alarma: int, usuario: Usuario) -> None:
        self._gestor.reconocer(id_alarma, usuario)

    def simular(
        self, usuario: Usuario, zona_id: str, variable: str, delta: float,
        *, gradual: bool = False,
    ) -> None:
        self._simulador.simular(usuario, zona_id, variable, delta, gradual=gradual)

    def configurar_horario(self, usuario: Usuario, inicio: str, fin: str) -> None:
        self._horario.establecer(usuario, inicio, fin)

    def configurar_riego(self, usuario: Usuario, horas: str, duracion) -> None:
        self._programa_riego.establecer(usuario, horas, duracion)

    def forzar_riego(self, usuario: Usuario, zona_id: str, segundos: float = 5) -> None:
        self._simulador.forzar_riego(usuario, zona_id, segundos)

    # --- Suscripción a eventos (Observer) ---
    def suscribir(self, tipo: str, callback) -> None:
        self._bus.suscribir(tipo, callback)