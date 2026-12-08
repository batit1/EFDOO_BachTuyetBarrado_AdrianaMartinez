"""Regresión lineal temporal para anticipar cruces de umbral."""
import math
from collections import deque
from threading import RLock


class PredictorLineal:
    def __init__(self, horizonte_s=900, ventana_s=1800):
        self._horizonte = horizonte_s
        self._ventana = ventana_s
        self._series = {}
        self._candado = RLock()

    def registrar(self, zona_id, variable, instante, valor):
        if not math.isfinite(valor):
            return
        with self._candado:
            serie = self._series.setdefault((zona_id, variable), deque(maxlen=1800))
            if serie and instante <= serie[-1][0]:
                return
            if serie and (instante - serie[-1][0]).total_seconds() > 120:
                serie.clear()
            serie.append((instante, valor))
            while serie and (instante - serie[0][0]).total_seconds() > self._ventana:
                serie.popleft()

    def prever(self, zona_id, variable, rango, ahora):
        with self._candado:
            serie = list(self._series.get((zona_id, variable), ()))
        if len(serie) < 5 or (ahora - serie[-1][0]).total_seconds() > 120:
            return None
        xs = [(t - serie[0][0]).total_seconds() for t, _ in serie]
        ys = [v for _, v in serie]
        if xs[-1] < 120 or not rango[0] <= ys[-1] <= rango[1]:
            return None
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        syy = sum((y - my) ** 2 for y in ys)
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        if sxx == 0 or syy == 0 or sxy ** 2 / (sxx * syy) < 0.8:
            return None
        pendiente = sxy / sxx
        limite = rango[1] if pendiente > 0 else rango[0]
        segundos = (limite - ys[-1]) / pendiente
        if 0 < segundos < self._horizonte:
            return {"direccion": "alta" if pendiente > 0 else "baja", "segundos": segundos}
        return None

    def olvidar_zona(self, zona_id):
        with self._candado:
            for clave in list(self._series):
                if clave[0] == zona_id:
                    del self._series[clave]
