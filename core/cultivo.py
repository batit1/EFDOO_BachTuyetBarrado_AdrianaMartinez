"""Perfiles de cultivo: los rangos ideales se guardan como datos.

El catálogo permite añadir un cultivo nuevo sin tocar el resto del código:
cada zona se construye a partir de un perfil (rangos ideales, icono y color).
"""
from dataclasses import dataclass

from core.excepciones import CultivoDesconocidoError


@dataclass(frozen=True)
class PerfilCultivo:
    nombre: str
    temp_min: float
    temp_max: float
    hum_min: float
    hum_max: float
    margen: float = 3.0  # histéresis: separa el umbral de encendido y apagado
    luz_min: float = 8000.0  # lux
    luz_max: float = 40000.0
    margen_luz: float = 13000.0  # mayor que la potencia de la lámpara
    emoji: str = "🌱"
    color: str = "#43a047"  # color de la cabecera de la zona en el plano

    @property
    def respuesta_termica(self) -> float:
        """Acoplamiento térmico del modelo según el intervalo tolerado por el cultivo."""
        return min(0.8, max(0.4, 6 / (self.temp_max - self.temp_min)))

    @property
    def perdida_humedad(self) -> float:
        """Pérdida por viento: mayor en cultivos que requieren más humedad."""
        return self.hum_base / 100

    def __post_init__(self):
        if (self.temp_min >= self.temp_max or self.hum_min >= self.hum_max
                or self.luz_min >= self.luz_max):
            raise ValueError(f"Rangos incoherentes en el perfil '{self.nombre}'")

    # Valores medios con los que arranca la simulación de una zona de este cultivo
    @property
    def temp_base(self) -> float:
        return (self.temp_min + self.temp_max) / 2

    @property
    def hum_base(self) -> float:
        return (self.hum_min + self.hum_max) / 2

    @property
    def luz_pico(self) -> float:
        """Luz natural máxima del mediodía: algo por debajo del máximo tolerado."""
        return 0.8 * self.luz_max

    def rango(self, variable: str) -> tuple:
        if variable == "temperatura":
            return self.temp_min, self.temp_max
        if variable == "humedad":
            return self.hum_min, self.hum_max
        if variable == "luz":
            return self.luz_min, self.luz_max
        raise ValueError(f"Variable desconocida: {variable}")

    def margen_de(self, variable: str) -> float:
        """Margen de histéresis de cada variable (la luz usa otra escala)."""
        return self.margen_luz if variable == "luz" else self.margen


def _perfil(nombre, emoji, color, temp, hum, luz):
    return PerfilCultivo(nombre, temp[0], temp[1], hum[0], hum[1],
                         luz_min=luz[0], luz_max=luz[1], emoji=emoji, color=color)


TOMATE = _perfil("Tomate", "🍅", "#e53935", (18, 28), (60, 80), (8000, 40000))
LECHUGA = _perfil("Lechuga", "🥬", "#7cb342", (12, 22), (70, 90), (6000, 25000))
ZANAHORIA = _perfil("Zanahoria", "🥕", "#fb8c00", (16, 24), (60, 80), (8000, 30000))
PIMIENTO = _perfil("Pimiento", "🫑", "#2e9e4f", (20, 30), (60, 80), (10000, 40000))
FRESA = _perfil("Fresa", "🍓", "#d81b60", (15, 25), (65, 85), (8000, 30000))
PEPINO = _perfil("Pepino", "🥒", "#558b2f", (20, 30), (65, 85), (10000, 40000))
BERENJENA = _perfil("Berenjena", "🍆", "#7b1fa2", (22, 30), (55, 75), (10000, 40000))
CEBOLLA = _perfil("Cebolla", "🧅", "#bf8a4b", (13, 24), (55, 75), (8000, 35000))
ALBAHACA = _perfil("Albahaca", "🌿", "#388e3c", (18, 30), (50, 70), (10000, 40000))
PATATA = _perfil("Patata", "🥔", "#8d6e63", (12, 22), (60, 80), (8000, 30000))
BROCOLI = _perfil("Brócoli", "🥦", "#2e7d32", (14, 22), (65, 85), (8000, 30000))

CATALOGO = {p.nombre: p for p in (
    TOMATE, LECHUGA, ZANAHORIA, PIMIENTO, FRESA, PEPINO,
    BERENJENA, CEBOLLA, ALBAHACA, PATATA, BROCOLI,
)}


def obtener_perfil(nombre: str) -> PerfilCultivo:
    """Busca un cultivo del catálogo por su nombre."""
    try:
        return CATALOGO[nombre]
    except KeyError:
        raise CultivoDesconocidoError(f"Cultivo desconocido: '{nombre}'") from None
