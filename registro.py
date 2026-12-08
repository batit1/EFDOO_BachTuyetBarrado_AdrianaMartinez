"""Registro persistente con rotación de los errores y eventos del servidor."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configurar_logging(carpeta: Path | None = None) -> Path:
    destino = (carpeta or Path(__file__).resolve().parent / "data" / "logs")
    destino.mkdir(parents=True, exist_ok=True)
    archivo = destino / "app.log"
    raiz = logging.getLogger()
    if not any(isinstance(h, RotatingFileHandler) and
               Path(h.baseFilename) == archivo.resolve() for h in raiz.handlers):
        rotativo = RotatingFileHandler(archivo, maxBytes=1_000_000, backupCount=3,
                                       encoding="utf-8")
        rotativo.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"))
        raiz.addHandler(rotativo)
    raiz.setLevel(logging.INFO)
    return archivo
