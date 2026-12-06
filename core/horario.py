"""Horario de iluminación: cuándo pueden estar encendidas las lámparas.

Lo elige el administrador y se guarda en SQLite (tabla configuracion), así
que se conserva al reiniciar. Admite horarios que cruzan la medianoche.
"""
import threading
from dataclasses import dataclass
from datetime import datetime, time

from auth.usuarios import CONFIGURAR, Usuario
from core.excepciones import HorarioInvalidoError
from db.repositorio import Repositorio

INICIO_DEFECTO = "06:00"
FIN_DEFECTO = "20:00"


def leer_hora(texto: str) -> time:
    """Convierte 'HH:MM' en una hora; lanza HorarioInvalidoError si no es válida."""
    try:
        return datetime.strptime(str(texto).strip(), "%H:%M").time()
    except ValueError as error:
        raise HorarioInvalidoError(f"Hora no válida: '{texto}' (usa el formato HH:MM)") from error


@dataclass(frozen=True)
class Horario:
    inicio: time
    fin: time

    def __post_init__(self):
        if self.inicio == self.fin:
            raise HorarioInvalidoError("La hora de inicio y la de fin no pueden ser iguales")

    def incluye(self, hora: time) -> bool:
        if self.inicio < self.fin:
            return self.inicio <= hora < self.fin
        return hora >= self.inicio or hora < self.fin  # cruza la medianoche

    @property
    def texto(self) -> str:
        return f"{self.inicio:%H:%M} – {self.fin:%H:%M}"


class GestorHorario:
    """Guarda el horario vigente y responde a '¿se puede iluminar ahora?'."""

    def __init__(self, reloj=datetime.now, huerto: str = ""):
        self._repo = Repositorio.instancia()
        self._reloj = reloj
        self._huerto = huerto  # cada huerto tiene su propio horario
        self._candado = threading.Lock()
        self._horario = Horario(
            leer_hora(self._repo.obtener_config(self._clave("luz_inicio"), INICIO_DEFECTO)),
            leer_hora(self._repo.obtener_config(self._clave("luz_fin"), FIN_DEFECTO)),
        )

    def _clave(self, nombre: str) -> str:
        return f"{nombre}:{self._huerto}" if self._huerto else nombre

    @property
    def horario(self) -> Horario:
        with self._candado:
            return self._horario

    def en_horario(self) -> bool:
        return self.horario.incluye(self._reloj().time())

    def establecer(self, usuario: Usuario, inicio: str, fin: str) -> Horario:
        usuario.exigir(CONFIGURAR)
        nuevo = Horario(leer_hora(inicio), leer_hora(fin))  # valida antes de guardar
        self._repo.guardar_config(self._clave("luz_inicio"), f"{nuevo.inicio:%H:%M}")
        self._repo.guardar_config(self._clave("luz_fin"), f"{nuevo.fin:%H:%M}")
        with self._candado:
            self._horario = nuevo
        self._repo.registrar_evento(usuario.nombre, "Horario de iluminación", nuevo.texto)
        return nuevo
