"""Motor ambiental con un ciclo serializado y vigilante independiente de las lecturas.

El mismo paso se ejecuta en el hilo de trabajo o directamente en tests con reloj
inyectado. Un RLock protege el ciclo, la instantánea, las altas/bajas y las órdenes.
"""
import math
import logging
import threading
from datetime import datetime

from auth.usuarios import Usuario
from core import eventos
from core.actuadores import EstadoActuador
from core.excepciones import (ActuadorNoEncontradoError, ConfiguracionInvalidaError,
                              InvernaderoError, ZonaNoEncontradaError)
from core.fallos import PlanificadorFallos
from core.prediccion import PredictorLineal
from db.repositorio import Repositorio


class Simulador:
    def __init__(self, zonas, bus, gestor, intervalo=1.0, *, reloj=datetime.now,
                 semilla=None, clima=None, sin_datos_s=60, fallos=None):
        if not math.isfinite(intervalo) or intervalo <= 0 or sin_datos_s <= 0:
            raise ConfiguracionInvalidaError("Los intervalos deben ser positivos")
        self._zonas = {}
        self._candado = threading.RLock()
        self._bus, self._gestor = bus, gestor
        self._intervalo, self._reloj, self._clima = intervalo, reloj, clima
        self._sin_datos_s = sin_datos_s
        self._repo = Repositorio.instancia()
        self._parar = threading.Event()
        self._hilo = None
        self._ultimo_paso = None
        self._ultimos_datos = {}
        self._con_error = set()
        self._fallos_aplicados = set()
        self._fallos = fallos or PlanificadorFallos(semilla)
        self._predictor = PredictorLineal()
        for zona in zonas:
            self.anadir_zona(zona)

    @property
    def zonas(self):
        with self._candado:
            return list(self._zonas.values())

    def zona(self, zona_id, huerto=None):
        with self._candado:
            zona = self._zonas.get(zona_id)
            if zona is None or (huerto is not None and zona.huerto != huerto):
                raise ZonaNoEncontradaError(f"No existe la zona '{zona_id}' en tu huerto")
            return zona

    @property
    def en_marcha(self):
        return self._hilo is not None and self._hilo.is_alive()

    def iniciar(self):
        with self._candado:
            if self.en_marcha:
                return
            self._parar.clear()
            self._hilo = threading.Thread(target=self._bucle, name="invernadero-vigilante", daemon=True)
            self._hilo.start()

    def detener(self):
        self._parar.set()
        hilo = self._hilo
        if hilo is not None and hilo is not threading.current_thread():
            hilo.join()  # no cerrar SQLite mientras el ciclo sigue escribiendo

    def _bucle(self):
        while not self._parar.is_set():
            try:
                self.paso()
            except Exception:
                # Un ciclo fallido no deja sin vigilancia al resto de la ejecución.
                logging.getLogger(__name__).exception("Error de ciclo del simulador")
            self._parar.wait(self._intervalo)

    def anadir_zona(self, zona):
        with self._candado:
            ahora = self._reloj()
            self._zonas[zona.id] = zona
            for sensor in zona.sensores:
                self._ultimos_datos[sensor.id] = ahora
                self._fallos.averiado(sensor.id, "sensor", ahora)
            for actuador in zona.actuadores:
                self._fallos.averiado(actuador.id, "actuador", ahora)
            for fila in self._repo.modos_actuadores(zona.id):
                actuador = next((a for a in zona.actuadores if a.id == fila["actuador_id"]), None)
                if actuador is None or fila["modo"] != "MANUAL":
                    continue
                caduca = datetime.fromisoformat(fila["caduca"])
                segundos = (caduca - ahora).total_seconds()
                if segundos >= 1:
                    actuador.cambiar_modo("MANUAL", bool(fila["encendido"]), segundos)
                else:
                    self._repo.guardar_modo(actuador.id, zona.id, "AUTO", False, None,
                                           "Sistema", ts=ahora.isoformat())

    def quitar_zona(self, zona_id):
        with self._candado:
            zona = self._zonas.pop(zona_id, None)
            if zona:
                for dispositivo in zona.sensores + zona.actuadores:
                    self._ultimos_datos.pop(dispositivo.id, None)
                    self._fallos_aplicados.discard(dispositivo.id)
                    self._con_error.discard(dispositivo.id)
                    self._fallos.olvidar(dispositivo.id)
            self._predictor.olvidar_zona(zona_id)

    def _actualizar_fallos(self, zona, ahora):
        for dispositivo in zona.sensores + zona.actuadores:
            sensor = dispositivo in zona.sensores
            fallo = self._fallos.averiado(dispositivo.id, "sensor" if sensor else "actuador", ahora)
            if fallo and dispositivo.id not in self._fallos_aplicados:
                dispositivo.desconectar() if sensor else dispositivo.averiar()
                self._fallos_aplicados.add(dispositivo.id)
            elif not fallo and dispositivo.id in self._fallos_aplicados:
                dispositivo.reconectar() if sensor else dispositivo.reparar()
                self._fallos_aplicados.remove(dispositivo.id)

    def paso(self):
        """Una muestra por sensor y vigilancia, sin sleeps; idempotente en el mismo instante."""
        with self._candado:
            ahora = self._reloj()
            if self._ultimo_paso is not None and ahora <= self._ultimo_paso:
                return
            dt = (ahora - self._ultimo_paso).total_seconds() if self._ultimo_paso else 1
            self._ultimo_paso = ahora
            if self._clima:
                self._clima.estado(ahora)
            for zona in list(self._zonas.values()):
                self._actualizar_fallos(zona, ahora)
                for actuador in zona.actuadores:
                    if actuador.caducar_manual():
                        self._repo.guardar_modo(actuador.id, zona.id, "AUTO", False, None,
                                               "Sistema", ts=ahora.isoformat())
                        self._bus.publicar(eventos.ACTUADOR_CAMBIO, zona=zona, actuador=actuador)
                for sensor in zona.sensores:
                    try:
                        propios = [a for a in zona.actuadores if a.VARIABLE == sensor.VARIABLE]
                        tau = 120 if any(a.activo for a in propios) else 60
                        factor = math.exp(-dt / tau)
                        sensor.relajar(factor)
                        for actuador in propios:
                            efecto = actuador.efecto()
                            # Luz instantánea; temperatura/humedad se integran en tiempo, no por llamada.
                            if sensor.VARIABLE != "luz":
                                efecto *= tau * (1 - factor) / 5
                            sensor.aplicar_efecto(efecto)
                        valor = sensor.leer()
                        self._ultimos_datos[sensor.id] = ahora
                        self._con_error.discard(sensor.id)
                        self._repo.guardar_lectura(zona.id, sensor.VARIABLE, valor, ts=ahora.isoformat())
                        self._predictor.registrar(zona.id, sensor.VARIABLE, ahora, valor)
                        self._bus.publicar(eventos.LECTURA, zona=zona, sensor=sensor, valor=valor)
                    except Exception as error:
                        if sensor.id not in self._con_error:
                            self._con_error.add(sensor.id)
                            self._repo.registrar_evento("Sistema", "Error de sensor", str(error), ts=ahora.isoformat())
                            self._bus.publicar(eventos.ERROR_LECTURA, zona=zona, sensor=sensor, error=error)
                # Se ejecuta incluso si TODOS los sensores fallan.
                self._vigilar_zona(zona, ahora)
                antes = {a.id: a.estado for a in zona.actuadores}
                zona.aplicar_automatismos()
                for actuador in zona.actuadores:
                    if actuador.estado != antes[actuador.id]:
                        self._repo.registrar_evento("Sistema", f"{actuador.NOMBRE} {actuador.estado.value}",
                                                   zona.nombre, ts=ahora.isoformat())
                        self._bus.publicar(eventos.ACTUADOR_CAMBIO, zona=zona, actuador=actuador)
                self._gestor.evaluar(zona)
                self._predecir(zona, ahora)
            self._gestor.escalar()

    def _vigilar_zona(self, zona, ahora):
        fallos = []
        for sensor in zona.sensores:
            if (ahora - self._ultimos_datos[sensor.id]).total_seconds() >= self._sin_datos_s:
                sensor.marcar_obsoleto()
                fallos.append(f"Sensor {sensor.id} sin datos")
        fallos.extend(f"Actuador {a.id} averiado" for a in zona.actuadores if a.estado is EstadoActuador.AVERIADO)
        self._gestor.sincronizar(zona.id, fallos, "FALLO")

    def vigilar(self):
        """Vigilante invocable sin adquisición, también para sensores que dejan de emitir."""
        with self._candado:
            ahora = self._reloj()
            for zona in self._zonas.values():
                self._vigilar_zona(zona, ahora)
            self._gestor.escalar()

    def _predecir(self, zona, ahora):
        avisos = []
        for sensor in zona.sensores:
            variable = sensor.VARIABLE
            if sensor.valor is None or (variable == "luz" and not zona.en_horario()):
                continue
            if variable == "humedad" and zona._regando_o_recien_regado():
                continue
            resultado = self._predictor.prever(zona.id, variable, zona.perfil.rango(variable), ahora)
            if resultado:
                avisos.append(f"Previsión: {variable} {resultado['direccion']} en menos de 15 min")
        self._gestor.sincronizar(zona.id, avisos, "PREDICTIVA")

    def configurar_actuador(self, usuario: Usuario, zona_id, actuador_id, modo, encendido=False, segundos=300):
        with self._candado:
            zona = self.zona(zona_id, usuario.huerto)
            actuador = next((a for a in zona.actuadores if a.id == actuador_id), None)
            if actuador is None:
                raise ActuadorNoEncontradoError("Ese actuador no pertenece a la zona")
            actuador.cambiar_modo(modo, encendido, segundos)
            caduca = actuador.caduca
            self._repo.guardar_modo(actuador.id, zona.id, modo, encendido,
                caduca.isoformat() if caduca else None, usuario.nombre, ts=self._reloj().isoformat())
            zona.aplicar_automatismos()
            self._bus.publicar(eventos.ACTUADOR_CAMBIO, zona=zona, actuador=actuador)

    def forzar_riego(self, usuario: Usuario, zona_id, segundos=5):
        with self._candado:
            zona = self.zona(zona_id, usuario.huerto)
            riego = next((a for a in zona.actuadores if a.VARIABLE == "humedad"), None)
            if riego is None:
                raise ActuadorNoEncontradoError("La zona no tiene riego")
            self.configurar_actuador(usuario, zona_id, riego.id, "MANUAL", True, segundos)

    def instantanea(self, huerto=None):
        with self._candado:
            return [{
                "id": z.id, "nombre": z.nombre, "cultivo": z.perfil.nombre,
                "emoji": z.perfil.emoji, "color": z.perfil.color,
                "estado": z.estado, "en_horario": z.en_horario(),
                "lecturas": {s.VARIABLE: (s.valor, s.unidad) for s in z.sensores},
                "rangos": {s.VARIABLE: z.perfil.rango(s.VARIABLE) for s in z.sensores},
                "actuadores": [{"id": a.id, "nombre": a.NOMBRE, "estado": a.estado.value,
                    "manual": a.manual, "origen": a.origen, "modo": a.modo,
                    "caduca": a.caduca.isoformat() if a.caduca else None} for a in z.actuadores],
            } for z in self._zonas.values() if huerto is None or z.huerto == huerto]
