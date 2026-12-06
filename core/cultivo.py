"""Perfiles de cultivo: los rangos ideales se guardan como datos."""
from dataclasses import dataclass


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

    def __post_init__(self):
        if (self.temp_min >= self.temp_max or self.hum_min >= self.hum_max
                or self.luz_min >= self.luz_max):
            raise ValueError(f"Rangos incoherentes en el perfil '{self.nombre}'")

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


TOMATE = PerfilCultivo("Tomate", temp_min=18, temp_max=28, hum_min=60, hum_max=80,
                       luz_min=8000, luz_max=40000)
LECHUGA = PerfilCultivo("Lechuga", temp_min=12, temp_max=22, hum_min=70, hum_max=90,
                        luz_min=6000, luz_max=25000)
ZANAHORIA = PerfilCultivo("Zanahoria", temp_min=16, temp_max=24, hum_min=60, hum_max=80,
                          luz_min=8000, luz_max=30000)
PIMIENTO = PerfilCultivo("Pimiento", temp_min=20, temp_max=30, hum_min=60, hum_max=80,
                         luz_min=10000, luz_max=40000)
FRESA = PerfilCultivo("Fresa", temp_min=15, temp_max=25, hum_min=65, hum_max=85,
                      luz_min=8000, luz_max=30000)
