"""Bitácora de acciones del huerto, consultada exclusivamente por la fachada."""
from nicegui import ui

from core.excepciones import InvernaderoError
from ui.contexto import invernadero
from ui.exportacion import csv_exportar
from ui.marco import marco
from ui.sesion import exigir_sesion


@ui.page("/actividad", title="Actividad · Invernadero")
def actividad() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    pagina = 1
    with marco("Actividad del huerto", usuario, "/actividad"):
        ui.label("Consulta los cambios realizados en tu huerto y descarga la bitácora.") \
            .classes("texto-secundario")
        with ui.card().classes("w-full gap-3"):
            with ui.row().classes("w-full gap-3 items-end"):
                accion = ui.select({"": "Todas las acciones"}, value="", label="Acción") \
                    .classes("w-full sm:w-56")
                desde = ui.input("Desde").props("type=date").classes("w-full sm:w-40")
                hasta = ui.input("Hasta").props("type=date").classes("w-full sm:w-40")
                ui.button("Exportar CSV", icon="download", on_click=lambda: exportar()) \
                    .props("outline")
            error = ui.label().classes("text-negative").props('role="alert"')

        esqueleto = ui.skeleton(type="rect").classes("w-full h-40")

        @ui.refreshable
        def listado() -> None:
            nonlocal pagina
            try:
                datos = invernadero.actividad(usuario, accion.value or None,
                                               desde.value or None, hasta.value or None,
                                               pagina=pagina)
            except InvernaderoError as exc:
                error.set_text(str(exc))
                return
            error.set_text("")
            opciones = {"": "Todas las acciones", **{a: a for a in datos["acciones"]}}
            accion.set_options(opciones)
            esqueleto.set_visibility(False)
            ui.label(f"{datos['total']} eventos").classes("texto-secundario text-sm")
            if not datos["filas"]:
                with ui.card().classes("w-full gap-2 estado-vacio"):
                    ui.icon("history", size="lg")
                    ui.label("No hay actividad para estos filtros.").classes("font-semibold")
                    ui.button("Limpiar filtros", on_click=limpiar).props("outline")
                return
            for fila in datos["filas"]:
                with ui.card().classes("w-full gap-1 tarjeta-actividad"):
                    with ui.row().classes("w-full items-center justify-between gap-2"):
                        ui.label(fila["accion"]).classes("font-semibold")
                        ui.label(fila["ts"].replace("T", " ")[:19]) \
                            .classes("texto-secundario text-sm")
                    ui.label(fila["detalle"] or "Sin detalles").classes("break-words")
                    ui.label(f"Por {fila['usuario']}").classes("texto-secundario text-sm")
            with ui.row().classes("w-full items-center justify-between gap-2"):
                anterior = ui.button("Anterior", icon="chevron_left", on_click=lambda: cambiar(-1)) \
                    .props("outline")
                anterior.set_enabled(pagina > 1)
                ui.label(f"Página {pagina} de {datos['paginas']}").props('role="status"')
                siguiente = ui.button("Siguiente", icon="chevron_right", on_click=lambda: cambiar(1)) \
                    .props("outline")
                siguiente.set_enabled(pagina < datos["paginas"])

        def cambiar(delta: int) -> None:
            nonlocal pagina
            pagina += delta
            listado.refresh()

        def filtrar() -> None:
            nonlocal pagina
            pagina = 1
            listado.refresh()

        def limpiar() -> None:
            accion.set_value("")
            desde.set_value("")
            hasta.set_value("")
            filtrar()

        def exportar() -> None:
            try:
                datos = invernadero.actividad(usuario, accion.value or None,
                                               desde.value or None, hasta.value or None,
                                               tamano=None)
            except InvernaderoError as exc:
                error.set_text(str(exc))
                return
            filas = [(f["ts"], f["accion"], f["detalle"], f["usuario"]) for f in datos["filas"]]
            ui.download(csv_exportar(("Fecha", "Acción", "Detalle", "Usuario"), filas),
                        filename="actividad-huerto.csv", media_type="text/csv")

        for campo in (accion, desde, hasta):
            campo.on_value_change(filtrar)
        ui.timer(0.05, listado, once=True)
