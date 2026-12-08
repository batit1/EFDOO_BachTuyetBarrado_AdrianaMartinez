"""Fallos transitorios poco frecuentes, programados por dispositivo."""
import random
from datetime import timedelta
from threading import RLock


class PlanificadorFallos:
    # Tiempo medio hasta fallo y duración de recuperación, en segundos simulados.
    PARAMETROS = {"sensor": (30 * 86400, (120, 900)),
                  "actuador": (90 * 86400, (300, 1800))}

    def __init__(self, semilla=None, parametros=None):
        self._semilla = semilla if semilla is not None else random.SystemRandom().getrandbits(128)
        self._parametros = parametros or self.PARAMETROS
        self._planes = {}
        self._candado = RLock()

    def averiado(self, dispositivo_id, tipo, ahora):
        with self._candado:
            espera, duracion = self._parametros[tipo]
            if dispositivo_id not in self._planes:
                azar = random.Random(f"{self._semilla}:{dispositivo_id}")
                inicio = ahora + timedelta(seconds=max(1, azar.expovariate(1 / espera)))
                fin = inicio + timedelta(seconds=azar.uniform(*duracion))
                self._planes[dispositivo_id] = (azar, inicio, fin)
            azar, inicio, fin = self._planes[dispositivo_id]
            while ahora >= fin:
                inicio = fin + timedelta(seconds=max(1, azar.expovariate(1 / espera)))
                fin = inicio + timedelta(seconds=azar.uniform(*duracion))
            self._planes[dispositivo_id] = (azar, inicio, fin)
            return inicio <= ahora < fin

    def olvidar(self, dispositivo_id):
        with self._candado:
            self._planes.pop(dispositivo_id, None)
