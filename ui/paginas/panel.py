"""Panel principal: estado de las zonas en vivo."""
from nicegui import ui

from ui.contexto import invernadero
from ui.marco import marco
from ui.sesion import exigir_sesion


@ui.page("/")
def panel() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    @ui.refreshable
    def tarjetas() -> None:
        with ui.row().classes("gap-4"):
            for zona in invernadero.instantanea():
                normal = zona["estado"] == "Normal"
                color = "bg-green-100 text-black" if normal else "bg-red-100 text-black"
                with ui.card().classes(f"w-80 {color}"):
                    ui.label(f"{zona['nombre']} ({zona['cultivo']})").classes("text-xl font-bold")
                    ui.label(zona["estado"]).classes("text-lg")
                    for variable, (valor, unidad) in zona["lecturas"].items():
                        texto = "—" if valor is None else f"{valor} {unidad}"
                        ui.label(f"{variable.capitalize()}: {texto}")
                    for act in zona["actuadores"]:
                        ui.label(f"{act['nombre']}: {act['estado']}")

    with marco("Panel", usuario):
        tarjetas()
        ui.timer(1.0, tarjetas.refresh)
