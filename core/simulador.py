"""Motor de la simulación (concurrencia).

Esquema productor-consumidor:
  - Un hilo por sensor (productores): genera lecturas y las deja en una cola.
  - Un único hilo consumidor: guarda en la base de datos, aplica los
    automatismos de la zona, evalúa alarmas y avisa por el bus de eventos.
Así solo un hilo escribe en SQLite y el estado de las zonas lo modifica un
único hilo, lo que evita condiciones de carrera.
"""
import queue
import threading

from auth.usuarios import FORZAR_RIEGO, SIMULAR, Usuario
from core import eventos
from core.alarma import GestorAlarmas
from core.excepciones import ActuadorAveriadoError
from db.repositorio import Repositorio


class Simulador:
    def __init__(self, zonas: list, bus: eventos.BusEventos,
                 gestor: GestorAlarmas, intervalo: float = 1.0):
        self._zonas = {z.id: z for z in zonas}
        self._bus = bus
        self._gestor = gestor
        self._intervalo = intervalo
        self._repo = Repositorio.instancia()
        self._cola = queue.Queue()
        self._parar = threading.Event()
        self._hilos = []
        self._con_error = set()  # sensores cuyo último error ya se registró
        self._averias = set()  # actuadores cuya avería ya se registró

    @property
    def zonas(self) -> list:
        return list(self._zonas.values())

    @property
    def en_marcha(self) -> bool:
        return any(h.is_alive() for h in self._hilos)

    # --- Ciclo de vida ---
    def iniciar(self) -> None:
        if self.en_marcha:
            return
        self._parar.clear()
        self._hilos = [threading.Thread(target=self._bucle_consumidor,
                                        name="consumidor", daemon=True)]
        for zona in self._zonas.values():
            for sensor in zona.sensores:
                self._hilos.append(threading.Thread(
                    target=self._bucle_sensor, args=(zona, sensor),
                    name=f"sensor-{sensor.id}", daemon=True))
        for hilo in self._hilos:
            hilo.start()

    def detener(self) -> None:
        self._parar.set()
        for hilo in self._hilos:
            hilo.join(timeout=2)
        self._hilos = []

    # --- Productores: un hilo por sensor ---
    def _bucle_sensor(self, zona, sensor) -> None:
        while not self._parar.is_set():
            try:
                propios = [a for a in zona.actuadores if a.VARIABLE == sensor.VARIABLE]
                # El efecto se disipa despacio con el actuador en marcha y rápido sin él
                sensor.relajar(0.9 if any(a.activo for a in propios) else 0.5)
                for actuador in propios:
                    sensor.aplicar_efecto(actuador.efecto())
                self._cola.put(("lectura", zona, sensor, sensor.leer()))
            except Exception as error:  # LecturaInvalidaError u otro fallo
                self._cola.put(("error", zona, sensor, error))
            self._parar.wait(self._intervalo)

    # --- Consumidor: único hilo que escribe en BD y cambia el estado ---
    def _bucle_consumidor(self) -> None:
        while not (self._parar.is_set() and self._cola.empty()):
            try:
                item = self._cola.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self._procesar(*item)
            except Exception as e:
                print(f"[Simulador] Error procesando {item[0]}: {e}")

    def _procesar(self, tipo, zona, sensor, dato) -> None:
        if tipo == "error":
            if sensor.id not in self._con_error:  # evita saturar el registro
                self._con_error.add(sensor.id)
                self._repo.registrar_evento("Sistema", "Lectura inválida", str(dato))
                self._bus.publicar(eventos.ERROR_LECTURA, zona=zona, sensor=sensor, error=dato)
            return
        self._con_error.discard(sensor.id)
        self._repo.guardar_lectura(zona.id, sensor.VARIABLE, dato)

        antes = {a.id: a.estado for a in zona.actuadores}
        try:
            zona.aplicar_automatismos()
        except ActuadorAveriadoError as e:
            if str(e) not in self._averias:
                self._averias.add(str(e))
                self._repo.registrar_evento("Sistema", "Fallo de actuador", str(e))
        for actuador in zona.actuadores:
            if actuador.estado != antes[actuador.id]:
                self._repo.registrar_evento(
                    "Sistema", f"{actuador.NOMBRE} {actuador.estado.value.lower()}",
                    f"{zona.nombre} ({actuador.origen})" if actuador.activo else zona.nombre)
                self._bus.publicar(eventos.ACTUADOR_CAMBIO, zona=zona, actuador=actuador)

        self._gestor.evaluar(zona)
        self._bus.publicar(eventos.LECTURA, zona=zona, sensor=sensor, valor=dato)

    # --- Operaciones para la interfaz ---
    def simular(
        self, usuario: Usuario, zona_id: str, variable: str, delta: float,
        *, gradual: bool = False,
    ) -> None:
        """Botón de simulación (solo administrador): empuja una variable."""
        usuario.exigir(SIMULAR)
        zona = self._zonas[zona_id]
        for sensor in zona.sensores:
            if sensor.VARIABLE == variable:
                sensor.forzar(delta, gradual=gradual)
                self._repo.registrar_evento(
                    usuario.nombre, "Simulación", f"{zona.nombre}: {variable} {delta:+g}")
                return
        raise ValueError(f"La zona {zona_id} no tiene sensor de {variable}")

    def forzar_riego(self, usuario: Usuario, zona_id: str, segundos: float = 5) -> None:
        """Riego manual (administrador u operario) durante unos segundos."""
        usuario.exigir(FORZAR_RIEGO)
        zona = self._zonas[zona_id]
        for actuador in zona.actuadores:
            if actuador.VARIABLE == "humedad":
                actuador.forzar(segundos)
                self._repo.registrar_evento(
                    usuario.nombre, "Forzar riego", f"{zona.nombre}: {segundos:g} s")
                self._bus.publicar(eventos.ACTUADOR_CAMBIO, zona=zona, actuador=actuador)
                return
        raise ValueError(f"La zona {zona_id} no tiene riego")

    def instantanea(self) -> list:
        """Foto del estado actual, lista para pintar en la interfaz."""
        return [{
            "id": z.id,
            "nombre": z.nombre,
            "cultivo": z.perfil.nombre,
            "estado": z.estado,
            "en_horario": z.en_horario(),
            "lecturas": {s.VARIABLE: (s.valor, s.unidad) for s in z.sensores},
            "rangos": {s.VARIABLE: z.perfil.rango(s.VARIABLE) for s in z.sensores},
            "actuadores": [{"nombre": a.NOMBRE, "estado": a.estado.value, "manual": a.manual,
                           "origen": a.origen}
                           for a in z.actuadores],
        } for z in self._zonas.values()]