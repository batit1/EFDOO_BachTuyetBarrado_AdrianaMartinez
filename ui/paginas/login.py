"""Página de inicio de sesión y registro de cuentas nuevas."""
from nicegui import ui

from core.excepciones import CredencialesInvalidasError, RegistroInvalidoError
from ui.contexto import invernadero
from ui.marco import configurar_tema
from ui.sesion import iniciar_sesion, usuario_actual


@ui.page("/login", title="Acceso · Invernadero")
def login() -> None:
    if usuario_actual() is not None:
        ui.navigate.to("/")
        return

    def entrar() -> None:
        error_acceso.set_text("")
        if not all([nombre.validate(), password.validate()]):
            return
        try:
            usuario = invernadero.autenticar(nombre.value or "", password.value or "")
        except CredencialesInvalidasError as e:
            password.value = ""
            error_acceso.set_text(str(e))
            password.run_method("focus")
            return
        iniciar_sesion(usuario)
        ui.navigate.to("/")

    def registrarse() -> None:
        error_registro.set_text("")
        validos = [campo.validate() for campo in (nuevo_nombre, nuevo_password, repetir)]
        if not all(validos):
            return
        try:
            usuario = invernadero.registrar(nuevo_nombre.value or "", nuevo_password.value or "")
        except RegistroInvalidoError as e:
            error_registro.set_text(str(e))
            return
        iniciar_sesion(usuario)
        ui.navigate.to("/")

    configurar_tema()
    with ui.column().classes("w-full min-h-screen items-center justify-center p-0 sm:p-3"):
        with ui.card().classes("w-full max-w-md min-w-0 p-4 sm:p-6 gap-3"):
            ui.label("🌱 Invernadero inteligente").classes("text-xl sm:text-2xl font-bold")
            with ui.tabs().classes("w-full") as pestanas:
                pestana_entrar = ui.tab("Iniciar sesión")
                pestana_crear = ui.tab("Crear cuenta")
            with ui.tab_panels(pestanas, value=pestana_entrar, animated=False).classes("w-full"):
                with ui.tab_panel(pestana_entrar).classes("p-0 gap-3"):
                    ui.label("Inicia sesión para ver tu huerto").classes("texto-secundario")
                    nombre = ui.input("Usuario", validation=lambda v: None if (v or "").strip()
                                      else "Introduce tu usuario.").classes("w-full") \
                        .props("autofocus autocomplete=username") \
                        .on("keydown.enter", entrar)
                    password = ui.input("Contraseña", password=True, password_toggle_button=True,
                        validation=lambda v: None if v else "Introduce tu contraseña.") \
                        .classes("w-full").props("autocomplete=current-password") \
                        .on("keydown.enter", entrar)
                    error_acceso = ui.label().classes("text-negative text-sm").props('role="alert"')
                    ui.button("Iniciar sesión", on_click=entrar).classes("w-full")
                with ui.tab_panel(pestana_crear).classes("p-0 gap-3"):
                    ui.label("Crea tu cuenta y tu propio huerto: tú eliges qué plantar") \
                        .classes("texto-secundario")
                    nuevo_nombre = ui.input("Usuario",
                        validation=lambda v: invernadero.validar_registro(v, "").get("nombre")) \
                        .classes("w-full").props("autocomplete=username") \
                        .on("keydown.enter", registrarse)
                    nuevo_password = ui.input("Contraseña", password=True,
                        password_toggle_button=True,
                        validation=lambda v: invernadero.validar_registro("", v).get("password")) \
                        .classes("w-full").props("autocomplete=new-password") \
                        .on("keydown.enter", registrarse)
                    repetir = ui.input("Repite la contraseña", password=True, password_toggle_button=True,
                        validation=lambda v: None if v and v == nuevo_password.value
                        else "Las contraseñas deben coincidir.") \
                        .props("autocomplete=new-password") \
                        .classes("w-full").on("keydown.enter", registrarse)
                    nuevo_password.on_value_change(lambda: repetir.validate() if repetir.value else None)
                    error_registro = ui.label().classes("text-negative text-sm").props('role="alert"')
                    ui.button("Crear cuenta y entrar", on_click=registrarse).classes("w-full")

            def enfocar_pestana(e) -> None:
                campo = nombre if e.value == "Iniciar sesión" else nuevo_nombre
                ui.timer(0.1, lambda: campo.run_method("focus"), once=True)

            pestanas.on_value_change(enfocar_pestana)
            for campo in (nombre, password):
                campo.on_value_change(lambda: error_acceso.set_text(""))
            for campo in (nuevo_nombre, nuevo_password, repetir):
                campo.on_value_change(lambda: error_registro.set_text(""))
