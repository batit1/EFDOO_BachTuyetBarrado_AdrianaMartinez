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

    def __post_init__(self):
        if self.temp_min >= self.temp_max or self.hum_min >= self.hum_max:
            raise ValueError(f"Rangos incoherentes en el perfil '{self.nombre}'")

    def rango(self, variable: str) -> tuple:
        if variable == "temperatura":
            return self.temp_min, self.temp_max
        if variable == "humedad":
            return self.hum_min, self.hum_max
        raise ValueError(f"Variable desconocida: {variable}")


TOMATE = PerfilCultivo("Tomate", temp_min=18, temp_max=28, hum_min=60, hum_max=80)
LECHUGA = PerfilCultivo("Lechuga", temp_min=12, temp_max=22, hum_min=70, hum_max=90)