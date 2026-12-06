"""Programa de riego: horas fijas del día a las que se riega unos segundos.

Lo configura el administrador y se guarda en SQLite (tabla configuracion).
Complementa al riego automático por sequedad: el riego programado se hace
aunque la humedad esté bien (como un riego de mantenimiento).
"""
import threading
from datetime import datetime

from auth.usuarios import CONFIGURAR, Usuario
from core.excepciones import HorarioInvalidoError
from core.horario import leer_hora
from db.repositorio import Repositorio

HORAS_DEFECTO = "07:00,19:00"
DURACION_DEFECTO = 6  # segundos
DURACION_MAXIMA = 60


class ProgramaRiego:
    def __init__(self, reloj=datetime.now, huerto: str = ""):
        self._repo = Repositorio.instancia()
        self._reloj = reloj
        self._huerto = huerto  # cada huerto tiene su propio programa
        self._candado = threading.Lock()
        self._ejecutados = set()  # (zona, fecha, "HH:MM") ya regados
        self._horas = self._leer_horas(
            self._repo.obtener_config(self._clave("riego_horas"), HORAS_DEFECTO))
        self._duracion = int(
            self._repo.obtener_config(self._clave("riego_duracion"), DURACION_DEFECTO))

    def _clave(self, nombre: str) -> str:
        return f"{nombre}:{self._huerto}" if self._huerto else nombre

    @staticmethod
    def _leer_horas(texto: str) -> tuple:
        partes = [p for p in str(texto).replace(";", ",").replace(" ", ",").split(",") if p]
        return tuple(sorted({f"{leer_hora(p):%H:%M}" for p in partes}))

    @property
    def horas(self) -> tuple:
        with self._candado:
            return self._horas

    @property
    def duracion_s(self) -> int:
        with self._candado:
            return self._duracion

    def toca(self, zona_id: str) -> bool:
        """True una sola vez por zona cuando llega una de las horas programadas."""
        ahora = self._reloj()
        with self._candado:
            hora = f"{ahora:%H:%M}"
            clave = (zona_id, ahora.date(), hora)
            if hora not in self._horas or clave in self._ejecutados:
                return False
            self._ejecutados = {c for c in self._ejecutados if c[1] == ahora.date()}
            self._ejecutados.add(clave)
            return True

    def establecer(self, usuario: Usuario, horas: str, duracion) -> None:
        usuario.exigir(CONFIGURAR)
        nuevas = self._leer_horas(horas)  # valida antes de guardar nada
        try:
            segundos = int(duracion)
        except (TypeError, ValueError) as error:
            raise HorarioInvalidoError("La duración del riego debe ser un número de segundos") from error
        if not 1 <= segundos <= DURACION_MAXIMA:
            raise HorarioInvalidoError(f"La duración debe estar entre 1 y {DURACION_MAXIMA} segundos")
        self._repo.guardar_config(self._clave("riego_horas"), ",".join(nuevas))
        self._repo.guardar_config(self._clave("riego_duracion"), segundos)
        with self._candado:
            self._horas, self._duracion = nuevas, segundos
        self._repo.registrar_evento(
            usuario.nombre, "Programa de riego",
            f"{', '.join(nuevas) or 'sin horas'} · {segundos} s")
