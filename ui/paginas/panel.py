"""Panel principal: plano interactivo del invernadero."""

from nicegui import ui

from auth.usuarios import FORZAR_RIEGO, RECONOCER_ALARMA, SIMULAR
from core.excepciones import InvernaderoError
from ui import plano
from ui.contexto import invernadero
from ui.marco import marco
from ui.sesion import exigir_sesion


def _fila_variable(zona: dict, variable: str) -> None:
    valor, unidad = zona["lecturas"][variable]
    minimo, maximo = zona["rangos"][variable]
    dentro = valor is not None and minimo <= valor <= maximo

    with ui.row().classes("items-center justify-between w-full"):
        ui.label(variable.capitalize()).classes("font-bold")
        ui.label("—" if valor is None else f"{valor} {unidad}")
        ui.label(f"ideal: {minimo:g}–{maximo:g} {unidad}").classes("text-sm text-gray-500")
        ui.icon(
            "check_circle" if dentro else "warning",
            color="green" if dentro else "red",
        )


def _abrir_detalle(zona_id: str, usuario) -> None:
    """Ventana con el detalle de una zona; se actualiza cada segundo."""
    with ui.dialog() as dialogo, ui.card().classes("w-[28rem] gap-2"):

        @ui.refreshable
        def contenido() -> None:
            zona = next((z for z in invernadero.instantanea() if z["id"] == zona_id), None)
            if zona is None:
                return

            ui.label(f"{zona['nombre']} ({zona['cultivo']})").classes("text-xl font-bold")
            normal = zona["estado"] == "Normal"
            ui.badge(zona["estado"], color="green" if normal else "red").classes("text-base")
            ui.separator()

            for variable in zona["lecturas"]:
                _fila_variable(zona, variable)

            ui.separator()
            ui.label("Dispositivos").classes("font-bold")
            for a in zona["actuadores"]:
                activo = a["estado"] == "Activo"
                texto = f"{a['nombre']}: {a['estado']}" + (" (manual)" if a["manual"] else "")
                with ui.row().classes("items-center gap-2"):
                    ui.icon(
                        "radio_button_checked" if activo else "radio_button_unchecked",
                        color="green" if activo else "grey",
                    )
                    ui.label(texto)

        contenido()
        timer = ui.timer(1.0, contenido.refresh)

        def regar() -> None:
            try:
                invernadero.forzar_riego(usuario, zona_id)
                ui.notify("Riego forzado durante 5 segundos", type="positive")
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")

        with ui.row().classes("w-full justify-end gap-2"):
            if usuario.puede(FORZAR_RIEGO):
                ui.button("Forzar riego", icon="water_drop", on_click=regar)
            ui.button("Cerrar", on_click=dialogo.close).props("flat")

    dialogo.on("hide", timer.cancel)
    dialogo.open()


@ui.page("/")
def panel() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return
    plano.preparar_pagina()

    with marco("Plano del invernadero", usuario):
        with ui.element("div").classes("plano-visor w-full"):
            with ui.element("div").classes("plano-lienzo"):
                dibujo = ui.html(plano.svg_plano(invernadero.instantanea()), sanitize=False)
            with ui.column().classes("absolute-top-right q-ma-sm gap-1").style("z-index: 10"):
                ui.button(
                    icon="add", on_click=lambda: ui.run_javascript("planoZoom(1.25)")
                ).props("round dense color=primary")
                ui.button(
                    icon="remove", on_click=lambda: ui.run_javascript("planoZoom(0.8)")
                ).props("round dense color=primary")
                ui.button(
                    icon="center_focus_strong",
                    on_click=lambda: ui.run_javascript("planoReset()"),
                ).props("round dense color=primary")

        ui.label(
            "Pulsa una zona para ver su detalle. Rueda del ratón para el zoom; "
            "arrastra para mover el plano."
        ).classes("text-sm text-gray-500")

    ui.on("zona_click", lambda e: _abrir_detalle(e.args["id"], usuario))
    ui.timer(1.0, lambda: dibujo.set_content(plano.svg_plano(invernadero.instantanea())))


@ui.page("/historial")
def historial() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    zonas = {zona["id"]: zona["nombre"] for zona in invernadero.instantanea()}
    variables = {"temperatura": "Temperatura", "humedad": "Humedad"}
    unidades = {"temperatura": "°C", "humedad": "%"}

    with marco("Histórico de lecturas", usuario):
        with ui.row().classes("gap-4"):
            zona = ui.select(zonas, value=next(iter(zonas)), label="Zona")
            variable = ui.select(variables, value="temperatura", label="Variable")

        @ui.refreshable
        def dibujar_grafica() -> None:
            lecturas = invernadero.lecturas(zona.value, variable.value, n=120)

            if not lecturas:
                ui.label("Aún no hay lecturas. Espera unos segundos y recarga la página.")
                return

            ui.echart({
                "tooltip": {"trigger": "axis"},
                "xAxis": {
                    "type": "category",
                    "data": [fila["ts"][11:19] for fila in lecturas],
                },
                "yAxis": {
                    "type": "value",
                    "name": unidades[variable.value],
                    "scale": True,
                },
                "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                "series": [{
                    "type": "line",
                    "name": variables[variable.value],
                    "data": [fila["valor"] for fila in lecturas],
                }],
            }).classes("w-full h-80")

        zona.on_value_change(dibujar_grafica.refresh)
        variable.on_value_change(dibujar_grafica.refresh)
        dibujar_grafica()


@ui.page("/alarmas")
def alarmas() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    with marco("Alarmas", usuario):
        with ui.row().classes("w-full items-center justify-between gap-2"):
            mostrar_recientes = ui.switch("Mostrar alarmas recientes")
            actualizar = ui.button("Actualizar", icon="refresh").props("outline")

        consulta_anterior = None

        def reconocer(id_alarma: int) -> None:
            try:
                invernadero.reconocer_alarma(id_alarma, usuario)
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")
            else:
                ui.notify("Alarma reconocida", type="positive")
            mostrar_alarmas.refresh()

        @ui.refreshable
        def mostrar_alarmas() -> None:
            nonlocal consulta_anterior
            filas = invernadero.alarmas(solo_abiertas=not mostrar_recientes.value)
            consulta_anterior = filas
            if not mostrar_recientes.value:
                filas = [fila for fila in filas if fila["estado"] == "Activa"]

            if not filas:
                mensaje = (
                    "Todavía no hay alarmas registradas."
                    if mostrar_recientes.value
                    else "No hay alarmas pendientes de reconocer."
                )
                with ui.card().classes("w-full"):
                    ui.label(mensaje)
                return

            estados = {
                "Activa": ("Pendiente de reconocer", "red"),
                "Reconocida": ("Reconocida", "orange-9"),
                "Resuelta": ("Resuelta", "green-8"),
            }

            for fila in filas:
                etiqueta, color = estados[fila["estado"]]
                fecha = fila["ts"].replace("T", " · ", 1)
                with ui.card().classes("w-full gap-1"):
                    with ui.row().classes("w-full items-center justify-between gap-2"):
                        ui.label(fila["descripcion"]).classes("text-lg font-bold")
                        ui.badge(etiqueta, color=color)

                    ui.label(f"{fila['zona']} · {fecha}").classes("text-sm text-gray-500")

                    if fila["reconocida_por"] and fila["ts_reconocida"]:
                        fecha_reconocida = fila["ts_reconocida"].replace("T", " · ", 1)
                        ui.label(
                            f"Reconocida por {fila['reconocida_por']} · {fecha_reconocida}"
                        ).classes("text-sm")

                    if fila["estado"] == "Activa" and usuario.puede(RECONOCER_ALARMA):
                        ui.button(
                            "Reconocer",
                            icon="done",
                            on_click=lambda id_alarma=fila["id"]: reconocer(id_alarma),
                        ).props("outline")

        def ajustar_temperatura(zona_id: str, delta: float) -> None:
            try:
                invernadero.simular(
                    usuario, zona_id, "temperatura", delta, gradual=delta != 0,
                )
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")

        def revisar_alarmas() -> None:
            filas = invernadero.alarmas(solo_abiertas=not mostrar_recientes.value)
            if filas != consulta_anterior:
                mostrar_alarmas.refresh()

        if usuario.puede(SIMULAR):
            zonas = {
                zona["id"]: zona["nombre"]
                for zona in invernadero.instantanea()
                if "temperatura" in zona["lecturas"]
            }

            if zonas:
                with ui.row().classes("w-full items-center gap-2"):
                    zona_prueba = ui.select(
                        zonas, value=next(iter(zonas)), label="Zona de prueba",
                    ).classes("w-48")
                    ui.button(
                        "Simular subida de temperatura",
                        icon="science",
                        on_click=lambda: ajustar_temperatura(zona_prueba.value, 12),
                    ).props("outline")
                    ui.button(
                        "Restablecer temperatura",
                        icon="restart_alt",
                        on_click=lambda: ajustar_temperatura(zona_prueba.value, 0),
                    ).props("flat")

                lectura_prueba = ui.label()

                def actualizar_temperatura() -> None:
                    zona = next(
                        z for z in invernadero.instantanea()
                        if z["id"] == zona_prueba.value
                    )
                    valor, unidad = zona["lecturas"]["temperatura"]
                    maximo = zona["rangos"]["temperatura"][1]
                    actual = "—" if valor is None else f"{valor:g} {unidad}"
                    lectura_prueba.set_text(
                        f"Temperatura actual: {actual} · Máximo: {maximo:g} {unidad}"
                    )

                zona_prueba.on_value_change(actualizar_temperatura)
                actualizar_temperatura()
                ui.timer(1.0, actualizar_temperatura)

        mostrar_recientes.on_value_change(mostrar_alarmas.refresh)
        actualizar.on_click(mostrar_alarmas.refresh)
        mostrar_alarmas()
        ui.timer(1.0, revisar_alarmas)