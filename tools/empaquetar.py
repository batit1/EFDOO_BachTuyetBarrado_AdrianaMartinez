"""Crea dist/EFDOO_Nombre.zip con solo código y documentación de entrega."""

import argparse
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


RAIZ = Path(__file__).resolve().parents[1]
EXCLUIR_DIRECTORIOS = {
    ".git", ".venv", "__pycache__", "data", "dist", ".nicegui",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "env", "venv",
}
EXCLUIR_ARCHIVOS = {".env", ".envrc"}


def empaquetar(destino: Path | None = None, raiz: Path = RAIZ) -> Path:
    """Genera un ZIP sin datos personales ni archivos temporales."""
    raiz = raiz.resolve()
    destino = (destino or raiz / "dist" / "EFDOO_Nombre.zip").resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    archivos = []
    for carpeta, directorios, nombres in os.walk(raiz, followlinks=False):
        directorios[:] = [nombre for nombre in directorios
                         if nombre not in EXCLUIR_DIRECTORIOS
                         and not (Path(carpeta) / nombre).is_symlink()]
        for nombre in nombres:
            ruta = Path(carpeta) / nombre
            if (ruta.is_symlink() or ruta == destino or nombre in EXCLUIR_ARCHIVOS
                    or ruta.suffix in {".pyc", ".pyo", ".log", ".db", ".sqlite", ".sqlite3"}):
                continue
            archivos.append(ruta)
    with ZipFile(destino, "w", compression=ZIP_DEFLATED, compresslevel=9) as zipf:
        for ruta in sorted(archivos):
            zipf.write(ruta, ruta.relative_to(raiz).as_posix())
    return destino


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, help="Ruta del ZIP (por defecto dist/EFDOO_Nombre.zip)")
    args = parser.parse_args()
    print(empaquetar(args.salida))
