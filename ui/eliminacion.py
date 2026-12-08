"""Ventana breve para deshacer el borrado antes de llamar a la fachada."""
import asyncio

from core.excepciones import InvernaderoError
from ui.contexto import invernadero


_pendientes = {}


def programar(usuario, zona_id: str, segundos: float = 10) -> None:
    clave = (usuario.nombre, zona_id)
    if clave in _pendientes:
        return

    async def ejecutar() -> None:
        try:
            await asyncio.sleep(segundos)
            try:
                invernadero.eliminar_zona(usuario, zona_id)
            except InvernaderoError:
                pass  # la zona pudo eliminarse en otra pestaña
        finally:
            if _pendientes.get(clave) is asyncio.current_task():
                _pendientes.pop(clave, None)

    _pendientes[clave] = asyncio.create_task(ejecutar())


def deshacer(usuario, zona_id: str) -> bool:
    tarea = _pendientes.pop((usuario.nombre, zona_id), None)
    if tarea is None:
        return False
    tarea.cancel()
    return True


def pendientes(usuario) -> set[str]:
    return {zona_id for (nombre, zona_id) in _pendientes if nombre == usuario.nombre}
