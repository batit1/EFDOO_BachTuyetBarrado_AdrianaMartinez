"""Sesión guardada en el servidor por NiceGUI; identidad resuelta por la fachada."""
from nicegui import app, ui

from ui.contexto import invernadero


CLAVE_SESION = "usuario_v2"


def iniciar_sesion(usuario) -> None:
    for clave in ("nombre", "rol", "huerto"):
        app.storage.user.pop(clave, None)
    app.storage.user[CLAVE_SESION] = usuario.nombre


def usuario_actual():
    nombre = app.storage.user.get(CLAVE_SESION)
    return invernadero.recuperar_usuario(nombre) if nombre else None


def cerrar_sesion() -> None:
    for clave in (CLAVE_SESION, "nombre", "rol", "huerto"):
        app.storage.user.pop(clave, None)
    ui.navigate.to("/login")


def exigir_sesion():
    usuario = usuario_actual()
    if usuario is None:
        ui.navigate.to("/login")
    return usuario
