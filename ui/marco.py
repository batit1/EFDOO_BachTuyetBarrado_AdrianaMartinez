"""Marco común de todas las páginas: cabecera, menú, usuario y modo oscuro."""
from contextlib import contextmanager

from nicegui import app, ui

from auth.usuarios import CONFIGURAR, Usuario
from ui.contexto import invernadero
from ui.sesion import cerrar_sesion

# (texto, ruta, icono, permiso necesario o None)
ENLACES = [
    ("Panel", "/", "dashboard", None),
    ("Histórico", "/historial", "show_chart", None),
    ("Alarmas", "/alarmas", "notifications", None),
    ("Programación", "/programacion", "schedule", CONFIGURAR),
]

@contextmanager
def marco(titulo: str, usuario: Usuario):
    ui.colors(primary="#2e7d32")
    oscuro = ui.dark_mode(app.storage.user.get("oscuro", False))

    def alternar_oscuro() -> None:
        oscuro.toggle()
        app.storage.user["oscuro"] = oscuro.value

    with ui.header().classes("items-center justify-between"):
        with ui.row().classes("items-center gap-2"):
            ui.label("🌱 Invernadero").classes("text-xl font-bold mr-4")
            for texto, ruta, icono, permiso in ENLACES:
                if permiso is None or usuario.puede(permiso):
                    with ui.button(texto, icon=icono,
                                   on_click=lambda r=ruta: ui.navigate.to(r)).props("flat color=white"):
                        if ruta == "/alarmas":
                            contador = ui.badge("0", color="red").props("floating")
                            contador.set_visibility(False)
        with ui.row().classes("items-center gap-2"):
            ui.label(f"{usuario.nombre} · {usuario.rol}")
            ui.button(icon="dark_mode", on_click=alternar_oscuro).props("flat round color=white")
            ui.button(icon="logout", on_click=cerrar_sesion).props("flat round color=white")

    with ui.column().classes("w-full max-w-5xl mx-auto p-4 gap-4"):
        ui.label(titulo).classes("text-2xl font-bold")
        yield

    # Contador de alarmas pendientes y aviso emergente cuando salta una nueva
    pendientes = lambda: [a for a in invernadero.alarmas(usuario.huerto, solo_abiertas=True)
                          if a["estado"] == "Activa"]
    conocidas = {a["id"] for a in pendientes()}

    def revisar_alarmas() -> None:
        actuales = pendientes()
        contador.set_text(str(len(actuales)))
        contador.set_visibility(bool(actuales))
        for alarma in actuales:
            if alarma["id"] not in conocidas:
                conocidas.add(alarma["id"])
                ui.notify(f"🔔 {alarma['descripcion']} en {alarma['zona']}", type="negative",
                          position="top-right", close_button=True, timeout=8000)

    revisar_alarmas()
    ui.timer(2.0, revisar_alarmas)
