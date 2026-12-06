"""Página de inicio de sesión y registro de cuentas nuevas."""
from nicegui import ui

from core.excepciones import CredencialesInvalidasError, RegistroInvalidoError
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

    def registrarse() -> None:
        if (nuevo_password.value or "") != (repetir.value or ""):
            ui.notify("Las contraseñas no coinciden", type="negative")
            return
        try:
            usuario = invernadero.registrar(nuevo_nombre.value or "", nuevo_password.value or "")
        except RegistroInvalidoError as e:
            ui.notify(str(e), type="negative")
            return
        iniciar_sesion(usuario)
        ui.navigate.to("/")

    ui.colors(primary="#2e7d32")
    with ui.column().classes("absolute-center items-center"):
        with ui.card().classes("w-96 p-6 gap-3"):
            ui.label("🌱 Invernadero inteligente").classes("text-2xl font-bold")
            with ui.tabs().classes("w-full") as pestanas:
                pestana_entrar = ui.tab("Entrar")
                pestana_crear = ui.tab("Crear cuenta")
            with ui.tab_panels(pestanas, value=pestana_entrar).classes("w-full"):
                with ui.tab_panel(pestana_entrar).classes("p-0 gap-3"):
                    ui.label("Inicia sesión para ver tu huerto").classes("text-gray-500")
                    nombre = ui.input("Usuario").classes("w-full").on("keydown.enter", entrar)
                    password = ui.input("Contraseña", password=True, password_toggle_button=True) \
                        .classes("w-full").on("keydown.enter", entrar)
                    ui.button("Entrar", on_click=entrar).classes("w-full")
                    ui.label("Cuentas de prueba: admin, operario o visitante "
                             "(contraseña: nombre + 123)").classes("text-xs text-gray-500")
                with ui.tab_panel(pestana_crear).classes("p-0 gap-3"):
                    ui.label("Crea tu cuenta y tu propio huerto: tú eliges qué plantar") \
                        .classes("text-gray-500")
                    nuevo_nombre = ui.input("Usuario (3-20 letras, números o _)").classes("w-full")
                    nuevo_password = ui.input("Contraseña (mínimo 6)", password=True,
                                              password_toggle_button=True).classes("w-full")
                    repetir = ui.input("Repite la contraseña", password=True) \
                        .classes("w-full").on("keydown.enter", registrarse)
                    ui.button("Crear cuenta y entrar", on_click=registrarse).classes("w-full")
