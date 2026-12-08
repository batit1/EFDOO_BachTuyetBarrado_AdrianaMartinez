"""Clima exterior compartido y reloj del modelo, sin dependencias externas."""
import math
import os
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import RLock

from core.excepciones import ConfiguracionInvalidaError


class RelojSimulado:
    def __init__(self, reloj=datetime.now, velocidad=None):
        try:
            self.velocidad = float(os.getenv("SIM_VELOCIDAD", "1") if velocidad is None else velocidad)
        except (TypeError, ValueError) as error:
            raise ConfiguracionInvalidaError("SIM_VELOCIDAD debe ser un número positivo") from error
        if not math.isfinite(self.velocidad) or not 0 < self.velocidad <= 86400:
            raise ConfiguracionInvalidaError("SIM_VELOCIDAD debe estar entre 0 (excluido) y 86400")
        self._reloj = reloj
        self._inicio = self._ultimo = reloj()
        self._candado = RLock()

    def __call__(self):
        with self._candado:
            self._ultimo = max(self._ultimo, self._inicio + (self._reloj() - self._inicio) * self.velocidad)
            return self._ultimo


@dataclass(frozen=True)
class EventoClimatico:
    nombre: str
    espera_h: float
    duracion_h: tuple
    temperatura: float
    humedad: float
    luz: float
    viento: float = 0


# Parámetros orientativos del modelo, no estadísticas de una ubicación concreta.
EVENTOS_CLIMA = (
    EventoClimatico("Ola de calor", 30 * 24, (12, 72), 10, -18, 1.05),
    EventoClimatico("Helada", 45 * 24, (2, 8), -20, 8, 1),
    EventoClimatico("Nublado", 12, (0.5, 6), -3, 10, 0.25),
    EventoClimatico("Ventolera", 48, (1 / 6, 2), -2, -12, 0.9, 10),
)


@dataclass(frozen=True)
class EstadoClima:
    instante: datetime
    temperatura: float
    humedad: float
    luz: float
    viento: float
    eventos: tuple


class ClimaExterior:
    def __init__(self, reloj=datetime.now, semilla=None, eventos=EVENTOS_CLIMA):
        self._reloj = reloj
        self._azar = random.Random(semilla)
        self._candado = RLock()
        self._eventos = {e.nombre: e for e in eventos}
        ahora = reloj()
        self._proximos = {e.nombre: ahora + self._espera(e) for e in eventos}
        self._activos = {}  # nombre -> (inicio, fin)

    def _espera(self, evento):
        return timedelta(seconds=max(1, self._azar.expovariate(1 / (evento.espera_h * 3600))))

    def estado(self, instante=None) -> EstadoClima:
        with self._candado:
            ahora = instante or self._reloj()
            # Procesa también intervalos saltados: la frecuencia de consulta no altera el clima.
            while self._proximos:
                nombre = min(self._proximos, key=self._proximos.get)
                inicio = self._proximos[nombre]
                if inicio > ahora:
                    break
                evento = self._eventos[nombre]
                if nombre == "Helada" and 7 <= inicio.hour < 22:
                    self._proximos[nombre] = inicio.replace(hour=22, minute=0, second=0, microsecond=0)
                    continue
                opuesto = "Helada" if nombre == "Ola de calor" else "Ola de calor"
                if nombre in ("Helada", "Ola de calor") and self._activos.get(opuesto, (inicio, inicio))[1] > inicio:
                    self._proximos[nombre] = self._activos[opuesto][1] + self._espera(evento)
                    continue
                fin = inicio + timedelta(hours=self._azar.uniform(*evento.duracion_h))
                self._activos[nombre] = (inicio, fin)
                self._proximos[nombre] = fin + self._espera(evento)
            activos = {n: fechas for n, fechas in self._activos.items() if fechas[0] <= ahora < fechas[1]}
            hora = ahora.hour + ahora.minute / 60 + ahora.second / 3600
            ciclo = math.cos(2 * math.pi * (hora - 15) / 24)
            temperatura, humedad = 18 + 7 * ciclo, 65 - 15 * ciclo
            luz = 60000 * max(0, math.sin(math.pi * (hora - 7) / 12)) if 7 <= hora <= 19 else 0
            viento = 1.5
            for nombre, (inicio, fin) in activos.items():
                e = self._eventos[nombre]
                # Entrada/salida progresiva de hasta 30 minutos, evitando saltos instantáneos.
                rampa = min(1800, (fin - inicio).total_seconds() / 4)
                intensidad = min(1, (ahora - inicio).total_seconds() / rampa,
                                 (fin - ahora).total_seconds() / rampa)
                temperatura += e.temperatura * intensidad
                humedad += e.humedad * intensidad
                luz *= 1 + (e.luz - 1) * intensidad
                viento += e.viento * intensidad
            return EstadoClima(ahora, temperatura, min(100, max(0, humedad)), luz, viento, tuple(activos))

    def condiciones_cultivo(self, perfil, instante=None) -> dict:
        exterior = self.estado(instante)
        return {
            "temperatura": perfil.temp_base + perfil.respuesta_termica * (exterior.temperatura - 18),
            "humedad": min(100, max(0, perfil.hum_base + 0.35 * (exterior.humedad - 65)
                                   - perfil.perdida_humedad * exterior.viento)),
            "luz": exterior.luz * perfil.luz_pico / 60000,
        }
