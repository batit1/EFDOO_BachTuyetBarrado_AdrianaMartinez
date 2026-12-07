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
        try:
            usuario = invernadero.autenticar(nombre.value or "", password.value or "")
        except CredencialesInvalidasError as e:
            error_acceso.set_text(str(e))
            password.value = ""
            password.run_method("focus")
            return
        iniciar_sesion(usuario)
        ui.navigate.to("/")

    def registrarse() -> None:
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

    def entrar_demo(cuenta: str) -> None:
        nombre.set_value(cuenta)
        password.set_value(cuenta + "123")
        entrar()

    configurar_tema()
    with ui.column().classes("w-full min-h-screen items-center justify-center p-3"):
        with ui.card().classes("w-full max-w-md p-4 sm:p-6 gap-3"):
            ui.label("🌱 Invernadero inteligente").classes("text-2xl font-bold")
            with ui.tabs().classes("w-full") as pestanas:
                pestana_entrar = ui.tab("Entrar")
                pestana_crear = ui.tab("Crear cuenta")
            with ui.tab_panels(pestanas, value=pestana_entrar, animated=False).classes("w-full"):
                with ui.tab_panel(pestana_entrar).classes("p-0 gap-3"):
                    ui.label("Inicia sesión para ver tu huerto").classes("texto-secundario")
                    nombre = ui.input("Usuario").classes("w-full") \
                        .props("autofocus autocomplete=username") \
                        .on("keydown.enter", lambda: password.run_method("focus"))
                    password = ui.input("Contraseña", password=True, password_toggle_button=True) \
                        .classes("w-full").props("autocomplete=current-password") \
                        .on("keydown.enter", entrar)
                    error_acceso = ui.label().classes("text-negative text-sm").props('role="alert"')
                    ui.button("Entrar", on_click=entrar).classes("w-full")
                    ui.label("Explora el huerto de demostración").classes("texto-secundario text-sm")
                    with ui.row().classes("w-full gap-2"):
                        for cuenta, rol in (("admin", "Administrador"), ("operario", "Operario"),
                                            ("visitante", "Visitante")):
                            ui.button(rol, on_click=lambda c=cuenta: entrar_demo(c)) \
                                .props("outline dense").tooltip(f"Entrar como {cuenta}")
                    ui.label("Administrador: configura · Operario: actúa · Visitante: consulta") \
                        .classes("text-xs texto-secundario")
                with ui.tab_panel(pestana_crear).classes("p-0 gap-3"):
                    ui.label("Crea tu cuenta y tu propio huerto: tú eliges qué plantar") \
                        .classes("texto-secundario")
                    nuevo_nombre = ui.input("Usuario (3-20 letras, números o _)",
                        validation=lambda v: invernadero.validar_registro(v, "").get("nombre")) \
                        .classes("w-full").props("autocomplete=username") \
                        .on("keydown.enter", lambda: nuevo_password.run_method("focus"))
                    nuevo_password = ui.input("Contraseña (mínimo 6)", password=True,
                        password_toggle_button=True,
                        validation=lambda v: invernadero.validar_registro("", v).get("password")) \
                        .classes("w-full").props("autocomplete=new-password") \
                        .on("keydown.enter", lambda: repetir.run_method("focus"))
                    repetir = ui.input("Repite la contraseña", password=True,
                        validation=lambda v: None if v and v == nuevo_password.value
                        else "Las contraseñas deben coincidir.") \
                        .props("autocomplete=new-password") \
                        .classes("w-full").on("keydown.enter", registrarse)
                    nuevo_password.on_value_change(lambda: repetir.validate() if repetir.value else None)
                    error_registro = ui.label().classes("text-negative text-sm").props('role="alert"')
                    ui.button("Crear cuenta y entrar", on_click=registrarse).classes("w-full")

            def enfocar_pestana(e) -> None:
                campo = nombre if e.value == "Entrar" else nuevo_nombre
                ui.timer(0.1, lambda: campo.run_method("focus"), once=True)

            pestanas.on_value_change(enfocar_pestana)
