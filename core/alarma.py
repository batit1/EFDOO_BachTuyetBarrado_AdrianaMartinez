"""Alarmas State: la recuperación resuelve tanto Activa como Reconocida.

El reconocimiento es una auditoría independiente: resolver nunca lo inventa ni lo borra.
"""
from abc import ABC, abstractmethod
from threading import RLock
from datetime import datetime
import math
from auth.usuarios import Usuario
from core import eventos
from core.excepciones import TransicionAlarmaError, ConfiguracionInvalidaError
from db.repositorio import Repositorio


class EstadoAlarma(ABC):
    NOMBRE = ""

    @abstractmethod
    def reconocer(self, alarma, usuario: str) -> None: ...

    @abstractmethod
    def condicion_terminada(self, alarma) -> None: ...


class Activa(EstadoAlarma):
    NOMBRE = "Activa"

    def reconocer(self, alarma, usuario):
        alarma._reconocida_por = usuario
        alarma._cambiar_estado(Reconocida() if alarma.vigente else Resuelta())

    def condicion_terminada(self, alarma):
        alarma._cambiar_estado(Resuelta())


class Reconocida(EstadoAlarma):
    NOMBRE = "Reconocida"

    def reconocer(self, alarma, usuario):
        raise TransicionAlarmaError("La alarma ya está reconocida")

    def condicion_terminada(self, alarma):
        alarma._cambiar_estado(Resuelta())


class Resuelta(EstadoAlarma):
    NOMBRE = "Resuelta"

    def reconocer(self, alarma, usuario):
        raise TransicionAlarmaError("La alarma ya está resuelta")

    def condicion_terminada(self, alarma):
        pass


class Alarma:
    def __init__(self, id_alarma: int, zona_id: str, descripcion: str, *,
                 creada=None, severidad="AVISO", tipo="UMBRAL"):
        self.creada = creada or datetime.now()
        self.severidad = severidad
        self.tipo = tipo
        self._id = id_alarma
        self._zona_id = zona_id
        self._descripcion = descripcion
        self._estado: EstadoAlarma = Activa()
        self._vigente = True  # ¿sigue dándose la condición que la provocó?
        self._reconocida_por = None

    @property
    def id(self): return self._id

    @property
    def zona_id(self): return self._zona_id

    @property
    def descripcion(self): return self._descripcion

    @property
    def estado(self) -> str: return self._estado.NOMBRE

    @property
    def vigente(self) -> bool: return self._vigente

    @property
    def reconocida_por(self): return self._reconocida_por

    @property
    def abierta(self) -> bool: return self.estado != "Resuelta"

    def _cambiar_estado(self, nuevo: EstadoAlarma) -> None:
        self._estado = nuevo

    def reconocer(self, usuario: str) -> None:
        self._estado.reconocer(self, usuario)

    def condicion_terminada(self) -> None:
        self._vigente = False
        self._estado.condicion_terminada(self)


class GestorAlarmas:
    """Deduplica por zona, tipo y descripción; conserva abiertas al reiniciar."""

    def __init__(self, bus: eventos.BusEventos, reloj=datetime.now, escalado_minutos=10):
        if not math.isfinite(escalado_minutos) or escalado_minutos <= 0:
            raise ConfiguracionInvalidaError("El plazo de escalado debe ser positivo")
        self._bus, self._reloj = bus, reloj
        self._escalado_s = escalado_minutos * 60
        self._candado = RLock()
        self._repo = Repositorio.instancia()
        self._abiertas = {}
        for fila in self._repo.listar_alarmas(solo_abiertas=True, limite=-1):
            alarma = Alarma(fila["id"], fila["zona_id"], fila["descripcion"],
                            creada=datetime.fromisoformat(fila["ts"]),
                            severidad=fila["severidad"], tipo=fila["tipo"])
            if fila["estado"] == "Reconocida":
                alarma._estado = Reconocida()
            alarma._reconocida_por = fila["reconocida_por"]
            self._abiertas[(alarma.zona_id, alarma.tipo, alarma.descripcion)] = alarma

    @property
    def abiertas(self):
        with self._candado:
            return list(self._abiertas.values())

    def evaluar(self, zona):
        with self._candado:
            actuales = set(zona.incidencias)
            # Una lectura ausente no demuestra recuperación de un umbral.
            for alarma in self._abiertas.values():
                if alarma.zona_id == zona.id and alarma.tipo == "UMBRAL":
                    variable = alarma.descripcion.split()[0].lower()
                    if zona.lectura(variable) is None:
                        actuales.add(alarma.descripcion)
            self.sincronizar(zona.id, actuales, "UMBRAL")

    def sincronizar(self, zona_id, descripciones, tipo, severidad="AVISO"):
        with self._candado:
            actuales = set(descripciones)
            ahora = self._reloj()
            for descripcion in sorted(actuales):
                clave = (zona_id, tipo, descripcion)
                if clave not in self._abiertas:
                    id_ = self._repo.crear_alarma(zona_id, descripcion, "Activa", severidad, tipo,
                                                ts=ahora.isoformat())
                    alarma = Alarma(id_, zona_id, descripcion, creada=ahora, severidad=severidad, tipo=tipo)
                    self._abiertas[clave] = alarma
                    self._bus.publicar(eventos.ALARMA_NUEVA, alarma=alarma)
            for clave, alarma in list(self._abiertas.items()):
                if clave[:2] == (zona_id, tipo) and alarma.descripcion not in actuales:
                    antes = alarma.estado
                    alarma.condicion_terminada()
                    self._persistir_cambio(clave, alarma, antes)

    def escalar(self):
        with self._candado:
            ahora = self._reloj()
            for alarma in self._abiertas.values():
                if (alarma.estado == "Activa" and alarma.severidad == "AVISO"
                        and (ahora - alarma.creada).total_seconds() >= self._escalado_s):
                    self._repo.escalar_alarma(alarma.id)
                    alarma.severidad = "CRITICA"
                    self._bus.publicar(eventos.ALARMA_CAMBIO, alarma=alarma)

    def olvidar_zona(self, zona_id):
        with self._candado:
            for clave in list(self._abiertas):
                if clave[0] == zona_id:
                    del self._abiertas[clave]

    def reconocer(self, id_alarma, usuario: Usuario, zonas_permitidas=None):
        with self._candado:
            for clave, alarma in list(self._abiertas.items()):
                if zonas_permitidas is not None and alarma.zona_id not in zonas_permitidas:
                    continue
                if alarma.id == id_alarma:
                    antes = alarma.estado
                    alarma.reconocer(usuario.nombre)
                    self._persistir_cambio(clave, alarma, antes)
                    self._repo.registrar_evento(usuario.nombre, "Reconocer alarma",
                        f"#{alarma.id} {alarma.descripcion} ({alarma.zona_id})", ts=self._reloj().isoformat())
                    return
            raise TransicionAlarmaError(f"No hay ninguna alarma abierta con id {id_alarma}")

    def _persistir_cambio(self, clave, alarma, antes):
        if alarma.estado == antes:
            return
        self._repo.actualizar_alarma(alarma.id, alarma.estado, alarma.reconocida_por,
                                    ts=self._reloj().isoformat())
        if not alarma.abierta:
            del self._abiertas[clave]
        self._bus.publicar(eventos.ALARMA_CAMBIO, alarma=alarma)
