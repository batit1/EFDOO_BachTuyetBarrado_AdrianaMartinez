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
from core.cultivo import CATALOGO, PerfilCultivo, obtener_perfil
from core.excepciones import HuertoError, ZonaNoEncontradaError
from core.horario import GestorHorario
from core.programacion import ProgramaRiego
from core.sensores import SensorHumedad, SensorLuz, SensorTemperatura
from core.simulador import Simulador
from core.zona import Zona
from db.repositorio import Repositorio


class ConstructorZona:
    """Builder: cada método devuelve self para encadenar las llamadas."""

    def __init__(self, id_zona: str, nombre: str, huerto: str = ""):
        self._id = id_zona
        self._nombre = nombre
        self._huerto = huerto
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

    def equipamiento_estandar(self) -> "ConstructorZona":
        """Sensores y actuadores habituales, con valores de arranque propios del cultivo."""
        p = self._perfil
        return (self.sensor_temperatura(p.temp_base).sensor_humedad(p.hum_base)
                .sensor_luz(p.luz_pico).ventilacion().riego().iluminacion())

    def construir(self) -> Zona:
        if self._perfil is None:
            raise ValueError(f"La zona '{self._nombre}' necesita un cultivo")
        zona = Zona(self._id, self._nombre, self._perfil, self._huerto)
        for sensor in self._sensores:
            zona.anadir_sensor(sensor)
        for actuador in self._actuadores:
            zona.anadir_actuador(actuador)
        return zona


ZONAS_DEMO = (
    ("z1", "Tomates", "Tomate"),
    ("z2", "Lechugas", "Lechuga"),
    ("z3", "Zanahorias", "Zanahoria"),
    ("z4", "Pimientos", "Pimiento"),
    ("z5", "Fresas", "Fresa"),
)
MAX_ZONAS_HUERTO = 6  # el plano tiene sitio para 6 zonas (3 columnas x 2 filas)
MAX_ZONAS_TOTAL = 60
MAX_LONGITUD_NOMBRE = 24


class Invernadero:
    def __init__(self, intervalo: float = 1.0, ruta_bd=None):
        self._repo = Repositorio.instancia(ruta_bd)
        self._auth = ServicioAuth()
        self._auth.sembrar_usuarios()
        self._bus = eventos.BusEventos()
        self._gestor = GestorAlarmas(self._bus)
        self._horarios = {}  # huerto -> GestorHorario
        self._programas = {}  # huerto -> ProgramaRiego
        self._sembrar_huerto_demo()
        zonas = [self._crear_zona(f["id"], f["huerto"], f["nombre"], f["cultivo"])
                 for f in self._repo.listar_zonas()]
        self._simulador = Simulador(zonas, self._bus, self._gestor, intervalo)

    # --- Montaje de zonas ---
    def _sembrar_huerto_demo(self) -> None:
        """La primera vez, el usuario admin recibe un huerto de demostración con 5 zonas."""
        if self._repo.obtener_config("demo_sembrada") is not None:
            return
        for id_zona, nombre, cultivo in ZONAS_DEMO:
            self._repo.crear_zona(id_zona, "admin", nombre, cultivo)
        self._repo.guardar_config("demo_sembrada", "1")

    def _horario_de(self, huerto: str) -> GestorHorario:
        if huerto not in self._horarios:
            self._horarios[huerto] = GestorHorario(huerto=huerto)
        return self._horarios[huerto]

    def _programa_de(self, huerto: str) -> ProgramaRiego:
        if huerto not in self._programas:
            self._programas[huerto] = ProgramaRiego(huerto=huerto)
        return self._programas[huerto]

    def _crear_zona(self, id_zona: str, huerto: str, nombre: str, cultivo: str) -> Zona:
        zona = (ConstructorZona(id_zona, nombre, huerto).cultivo(obtener_perfil(cultivo))
                .equipamiento_estandar().construir())
        zona.asignar_horario(self._horario_de(huerto))
        zona.asignar_programa_riego(self._programa_de(huerto))
        return zona

    # --- Ciclo de vida ---
    def iniciar(self) -> None:
        self._simulador.iniciar()

    def detener(self) -> None:
        self._simulador.detener()

    # --- Usuarios ---
    def autenticar(self, nombre: str, password: str) -> Usuario:
        return self._auth.autenticar(nombre, password)

    def registrar(self, nombre: str, password: str) -> Usuario:
        """Crea una cuenta nueva con su huerto vacío."""
        return self._auth.registrar(nombre, password)

    def validar_registro(self, nombre: str, password: str) -> dict:
        """Errores por campo, sin crear cuentas; registrar sigue siendo la autoridad."""
        errores = {}
        if not self._auth.NOMBRE_VALIDO.fullmatch((nombre or "").strip().lower()):
            errores["nombre"] = "Usa de 3 a 20 letras, números o guiones bajos."
        if len(password or "") < self._auth.MIN_PASSWORD:
            errores["password"] = f"Usa al menos {self._auth.MIN_PASSWORD} caracteres."
        return errores

    # --- Catálogo y zonas del huerto ---
    def catalogo(self) -> list:
        return [{"nombre": p.nombre, "emoji": p.emoji, "temp": (p.temp_min, p.temp_max),
                 "hum": (p.hum_min, p.hum_max), "luz": (p.luz_min, p.luz_max)}
                for p in CATALOGO.values()]

    def zonas_de(self, huerto: str) -> list:
        return [z for z in self._simulador.zonas if z.huerto == huerto]

    def capacidad_zonas(self, huerto: str) -> dict:
        """Disponibilidad para la UI; anadir_zona vuelve a comprobar ambos límites."""
        actuales = len(self.zonas_de(huerto))
        motivo = ""
        if actuales >= MAX_ZONAS_HUERTO:
            motivo = f"Has llegado al máximo de {MAX_ZONAS_HUERTO} zonas."
        elif len(self._simulador.zonas) >= MAX_ZONAS_TOTAL:
            motivo = "El sistema ha alcanzado su capacidad de zonas."
        return {"actuales": actuales, "maximo": MAX_ZONAS_HUERTO,
                "puede_anadir": not motivo, "motivo": motivo}

    def _zona(self, huerto: str, zona_id: str) -> Zona:
        """La zona, solo si pertenece al huerto indicado."""
        return self._simulador.zona(zona_id, huerto)

    def anadir_zona(self, usuario: Usuario, nombre: str, cultivo: str) -> str:
        usuario.exigir(CONFIGURAR)
        perfil = obtener_perfil(cultivo)
        nombre = (nombre or "").strip() or perfil.nombre
        if len(nombre) > MAX_LONGITUD_NOMBRE:
            raise HuertoError(f"El nombre de la zona admite como máximo {MAX_LONGITUD_NOMBRE} caracteres")
        if len(self.zonas_de(usuario.huerto)) >= MAX_ZONAS_HUERTO:
            raise HuertoError(f"Tu huerto ya tiene el máximo de {MAX_ZONAS_HUERTO} zonas")
        if len(self._simulador.zonas) >= MAX_ZONAS_TOTAL:
            raise HuertoError("El sistema ha alcanzado el máximo de zonas")
        id_zona = self._repo.siguiente_id_zona()
        self._repo.crear_zona(id_zona, usuario.huerto, nombre, perfil.nombre)
        self._simulador.anadir_zona(self._crear_zona(id_zona, usuario.huerto, nombre, perfil.nombre))
        self._repo.registrar_evento(usuario.nombre, "Añadir zona", f"{nombre} ({perfil.nombre})")
        return id_zona

    def eliminar_zona(self, usuario: Usuario, zona_id: str) -> None:
        usuario.exigir(CONFIGURAR)
        zona = self._zona(usuario.huerto, zona_id)
        self._simulador.quitar_zona(zona_id)
        self._gestor.olvidar_zona(zona_id)
        self._repo.borrar_zona(zona_id)
        self._repo.registrar_evento(usuario.nombre, "Eliminar zona", f"{zona.nombre} ({zona.perfil.nombre})")

    # --- Consulta (siempre limitada al huerto del usuario) ---
    def instantanea(self, huerto: str = None) -> list:
        return self._simulador.instantanea(huerto)

    def nombre_zona(self, zona_id: str) -> str:
        return next((z.nombre for z in self._simulador.zonas if z.id == zona_id), zona_id)

    def alarmas(self, huerto: str, solo_abiertas: bool = False, limite: int = 100) -> list:
        ids = [z.id for z in self.zonas_de(huerto)]
        filas = self._repo.listar_alarmas(solo_abiertas, limite, zonas=ids)
        for fila in filas:
            fila["zona"] = self.nombre_zona(fila["zona_id"])
        return filas

    def eventos(self, limite: int = 100) -> list:
        return self._repo.listar_eventos(limite)

    def horario_iluminacion(self, huerto: str) -> dict:
        gestor = self._horario_de(huerto)
        h = gestor.horario
        return {"inicio": f"{h.inicio:%H:%M}", "fin": f"{h.fin:%H:%M}",
                "en_horario": gestor.en_horario()}

    def programa_riego(self, huerto: str) -> dict:
        programa = self._programa_de(huerto)
        return {"horas": ", ".join(programa.horas), "duracion": programa.duracion_s}

    # --- Posiciones de las zonas en el plano (se guardan en SQLite) ---
    def posiciones_zonas(self, huerto: str) -> dict:
        propias = {z.id for z in self.zonas_de(huerto)}
        posiciones = {}
        for clave, valor in self._repo.listar_config("pos_").items():
            if clave[4:] not in propias:
                continue
            try:
                x, y = valor.split(",")
                posiciones[clave[4:]] = (float(x), float(y))
            except ValueError:
                continue  # dato corrupto: se usa la posición por defecto
        return posiciones

    def mover_zona(self, usuario: Usuario, zona_id: str, x: float, y: float) -> None:
        usuario.exigir(CONFIGURAR)
        zona = self._zona(usuario.huerto, zona_id)
        self._repo.guardar_config(f"pos_{zona_id}", f"{float(x):.0f},{float(y):.0f}")
        self._repo.registrar_evento(
            usuario.nombre, "Mover zona", f"{zona.nombre}: {float(x):.0f}, {float(y):.0f}")

    def restablecer_posiciones(self, usuario: Usuario) -> None:
        usuario.exigir(CONFIGURAR)
        for zona in self.zonas_de(usuario.huerto):
            self._repo.borrar_config(f"pos_{zona.id}")
        self._repo.registrar_evento(usuario.nombre, "Restablecer plano", "")

    def lecturas(self, usuario: Usuario, zona_id: str, variable: str, n: int = 60) -> list:
        self._zona(usuario.huerto, zona_id)  # comprueba que la zona es suya
        return self._repo.ultimas_lecturas(zona_id, variable, n)

    # --- Acciones (cada una comprueba el permiso y que la zona sea del usuario) ---
    def reconocer_alarma(self, id_alarma: int, usuario: Usuario) -> None:
        propias = {z.id for z in self.zonas_de(usuario.huerto)}
        self._gestor.reconocer(id_alarma, usuario, zonas_permitidas=propias)

    def simular(
        self, usuario: Usuario, zona_id: str, variable: str, delta: float,
        *, gradual: bool = False,
    ) -> None:
        self._simulador.simular(usuario, zona_id, variable, delta, gradual=gradual)

    def configurar_horario(self, usuario: Usuario, inicio: str, fin: str) -> None:
        self._horario_de(usuario.huerto).establecer(usuario, inicio, fin)

    def configurar_riego(self, usuario: Usuario, horas: str, duracion) -> None:
        self._programa_de(usuario.huerto).establecer(usuario, horas, duracion)

    def forzar_riego(self, usuario: Usuario, zona_id: str, segundos: float = 5) -> None:
        self._simulador.forzar_riego(usuario, zona_id, segundos)

    # --- Suscripción a eventos (Observer) ---
    def suscribir(self, tipo: str, callback) -> None:
        self._bus.suscribir(tipo, callback)
