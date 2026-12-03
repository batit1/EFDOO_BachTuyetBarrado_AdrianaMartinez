"""Punto de entrada: python app.py"""
from nicegui import app, ui

from core.invernadero import Invernadero

invernadero = Invernadero()
invernadero.iniciar()
app.on_shutdown(invernadero.detener)


@ui.refreshable
def tarjetas() -> None:
    with ui.row().classes("gap-4"):
        for zona in invernadero.instantanea():
            color = "bg-green-100" if zona["estado"] == "Normal" else "bg-red-100"
            with ui.card().classes(f"w-80 {color}"):
                ui.label(f"{zona['nombre']} ({zona['cultivo']})").classes("text-xl font-bold")
                ui.label(zona["estado"]).classes("text-lg")
                for variable, (valor, unidad) in zona["lecturas"].items():
                    texto = "—" if valor is None else f"{valor} {unidad}"
                    ui.label(f"{variable.capitalize()}: {texto}")
                for act in zona["actuadores"]:
                    ui.label(f"{act['nombre']}: {act['estado']}")


@ui.page("/")
def inicio() -> None:
    ui.label("Invernadero inteligente 🌱").classes("text-2xl font-bold")
    tarjetas()
    ui.timer(1.0, tarjetas.refresh)


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="Invernadero", port=8080, reload=False)