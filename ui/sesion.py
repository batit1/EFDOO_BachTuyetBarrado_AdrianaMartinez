"""Sesión del usuario (se guarda en el navegador con app.storage.user)."""
from nicegui import app, ui

from auth.usuarios import Usuario, crear_usuario


def iniciar_sesion(usuario: Usuario) -> None:
    # Solo se guardan datos simples; el objeto Usuario se recrea al necesitarlo
    app.storage.user["nombre"] = usuario.nombre
    app.storage.user["rol"] = usuario.rol
    app.storage.user["huerto"] = usuario.huerto


def usuario_actual():
    nombre = app.storage.user.get("nombre")
    rol = app.storage.user.get("rol")
    if not nombre or not rol:
        return None
    try:
        return crear_usuario(nombre, rol, app.storage.user.get("huerto"))
    except ValueError:
        return None


def cerrar_sesion() -> None:
    app.storage.user.pop("nombre", None)
    app.storage.user.pop("rol", None)
    app.storage.user.pop("huerto", None)
    ui.navigate.to("/login")


def exigir_sesion():
    """Devuelve el usuario o redirige al login (y devuelve None)."""
    usuario = usuario_actual()
    if usuario is None:
        ui.navigate.to("/login")
    return usuario
