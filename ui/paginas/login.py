"""Página de inicio de sesión."""
from nicegui import ui

from core.excepciones import CredencialesInvalidasError
from ui.contexto import invernadero
from ui.sesion import iniciar_sesion, usuario_actual


@ui.page("/login")
def login() -> None:
    if usuario_actual() is not None:
        ui.navigate.to("/")
        return

    def entrar() -> None:
        try:
            usuario = invernadero.autenticar(nombre.value or "", password.value or "")
        except CredencialesInvalidasError as e:
            ui.notify(str(e), type="negative")
            password.value = ""
            return
        iniciar_sesion(usuario)
        ui.navigate.to("/")

    ui.colors(primary="#2e7d32")
    with ui.column().classes("absolute-center items-center"):
        with ui.card().classes("w-96 p-6 gap-3"):
            ui.label("🌱 Invernadero inteligente").classes("text-2xl font-bold")
            ui.label("Inicia sesión para continuar").classes("text-gray-500")
            nombre = ui.input("Usuario").classes("w-full").on("keydown.enter", entrar)
            password = ui.input("Contraseña", password=True, password_toggle_button=True) \
                .classes("w-full").on("keydown.enter", entrar)
            ui.button("Entrar", on_click=entrar).classes("w-full")
            ui.label("Cuentas de prueba: admin, operario o visitante "
                     "(contraseña: nombre + 123)").classes("text-xs text-gray-500")
