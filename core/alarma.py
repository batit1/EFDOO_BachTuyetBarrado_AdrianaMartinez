"""Alarmas con patrón State.

Ciclo de vida:  Activa --(reconocer)--> Reconocida --(condición termina)--> Resuelta
Si la condición termina antes de que alguien la reconozca, la alarma sigue
Activa hasta que un usuario la reconoce (esperamos su feedback) y entonces
pasa directamente a Resuelta.
"""
from abc import ABC, abstractmethod
from threading import RLock
from auth.usuarios import RECONOCER_ALARMA, Usuario
from core import eventos
from core.excepciones import TransicionAlarmaError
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
        pass  # espera el feedback del usuario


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
    def __init__(self, id_alarma: int, zona_id: str, descripcion: str):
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
    """Crea, actualiza y persiste las alarmas; avisa por el bus de eventos."""

    def __init__(self, bus: eventos.BusEventos):
        self._bus = bus
        self._candado = RLock()
        self._repo = Repositorio.instancia()
        self._abiertas = {}  # (zona_id, descripcion) -> Alarma
        self._repo.cerrar_alarmas_abiertas()

    @property
    def abiertas(self) -> list:
        return [a for a in self._abiertas.values() if a.abierta]


    def evaluar(self, zona) -> None:
        """Compara las incidencias de la zona con las alarmas abiertas."""
        with self._candado:
            self._evaluar_zona(zona)

    def _evaluar_zona(self, zona) -> None:
        actuales = set(zona.incidencias)
        for descripcion in actuales:
            clave = (zona.id, descripcion)
            if clave not in self._abiertas:
                id_ = self._repo.crear_alarma(zona.id, descripcion, "Activa")
                alarma = Alarma(id_, zona.id, descripcion)
                self._abiertas[clave] = alarma
                self._bus.publicar(eventos.ALARMA_NUEVA, alarma=alarma)
        for clave, alarma in list(self._abiertas.items()):
            if clave[0] == zona.id and clave[1] not in actuales and alarma.vigente:
                antes = alarma.estado
                alarma.condicion_terminada()
                self._persistir_cambio(clave, alarma, antes)

    def olvidar_zona(self, zona_id: str) -> None:
        """Descarta las alarmas abiertas de una zona que se ha eliminado."""
        with self._candado:
            for clave in [c for c in self._abiertas if c[0] == zona_id]:
                del self._abiertas[clave]

    def reconocer(self, id_alarma: int, usuario: Usuario, zonas_permitidas=None) -> None:
        """'zonas_permitidas' limita el reconocimiento a las zonas del huerto del usuario."""
        usuario.exigir(RECONOCER_ALARMA)
        with self._candado:
            self._reconocer(id_alarma, usuario, zonas_permitidas)

    def _reconocer(self, id_alarma: int, usuario: Usuario, zonas_permitidas=None) -> None:
        for clave, alarma in self._abiertas.items():
            if zonas_permitidas is not None and alarma.zona_id not in zonas_permitidas:
                continue
            if alarma.id == id_alarma:
                antes = alarma.estado
                alarma.reconocer(usuario.nombre)
                self._repo.registrar_evento(
                    usuario.nombre, "Reconocer alarma",
                    f"#{alarma.id} {alarma.descripcion} ({alarma.zona_id})",
                )
                self._persistir_cambio(clave, alarma, antes)
                return
        raise TransicionAlarmaError(f"No hay ninguna alarma abierta con id {id_alarma}")

    def _persistir_cambio(self, clave, alarma, antes) -> None:
        if alarma.estado == antes:
            return
        self._repo.actualizar_alarma(alarma.id, alarma.estado, alarma.reconocida_por)
        if not alarma.abierta:
            del self._abiertas[clave]
        self._bus.publicar(eventos.ALARMA_CAMBIO, alarma=alarma)