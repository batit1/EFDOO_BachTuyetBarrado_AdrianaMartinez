"""Configuración de arranque a partir del entorno, sin credenciales embebidas."""

import logging
import math
import os
import secrets
from dataclasses import dataclass

VALORES_VERDADEROS = {"1", "true", "yes", "si", "sí", "on"}


def modo_demo_activo() -> bool:
    """MODO_DEMO=1 habilita los incidentes de demostración y el escalado rápido de alarmas."""
    return os.getenv("MODO_DEMO", "").strip().lower() in VALORES_VERDADEROS


@dataclass(frozen=True)
class Configuracion:
    storage_secret: str
    puerto: int
    sim_velocidad: float
    modo_demo: bool = False

    @classmethod
    def desde_entorno(cls) -> "Configuracion":
        logger = logging.getLogger(__name__)
        secreto = os.getenv("STORAGE_SECRET", "")
        if not secreto:
            secreto = secrets.token_urlsafe(48)
            logger.warning("STORAGE_SECRET no definido: se generó uno temporal; las sesiones caducarán al reiniciar")
        elif len(secreto) < 32:
            logger.warning("STORAGE_SECRET demasiado corto: se usa un secreto temporal seguro")
            secreto = secrets.token_urlsafe(48)

        try:
            puerto = int(os.getenv("PORT", "8080"))
            if not 1 <= puerto <= 65535:
                raise ValueError
        except ValueError:
            logger.warning("PORT inválido: se usará 8080")
            puerto = 8080

        try:
            velocidad = float(os.getenv("SIM_VELOCIDAD", "1"))
            if not math.isfinite(velocidad) or not 0 < velocidad <= 86400:
                raise ValueError
        except ValueError:
            logger.warning("SIM_VELOCIDAD inválida: se usará 1")
            velocidad = 1.0
        return cls(secreto, puerto, velocidad, modo_demo_activo())