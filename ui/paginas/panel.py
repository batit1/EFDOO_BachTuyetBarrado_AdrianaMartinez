"""Panel principal: plano interactivo del invernadero."""

from nicegui import ui

from auth.usuarios import CONFIGURAR, FORZAR_RIEGO, RECONOCER_ALARMA, SIMULAR
from core.excepciones import InvernaderoError
from ui import plano
from ui.contexto import invernadero
from ui.marco import marco
from ui.sesion import exigir_sesion


def _fila_variable(zona: dict, variable: str) -> None:
    valor, unidad = zona["lecturas"][variable]
    minimo, maximo = zona["rangos"][variable]
    dentro = valor is not None and minimo <= valor <= maximo
    oscuridad_esperada = (
        variable == "luz" and valor is not None and valor < minimo and not zona["en_horario"]
    )

    with ui.row().classes("items-center justify-between w-full"):
        ui.label("Luz" if variable == "luz" else variable.capitalize()).classes("font-bold")
        ui.label("—" if valor is None else f"{valor:g} {unidad}")
        ui.label(f"ideal: {minimo:g}–{maximo:g} {unidad}").classes("text-sm text-gray-500")
        if oscuridad_esperada:  # fuera de horario la oscuridad es normal
            ui.icon("dark_mode", color="grey")
        else:
            ui.icon(
                "check_circle" if dentro else "warning",
                color="green" if dentro else "red",
            )


def _abrir_detalle(zona_id: str, usuario) -> None:
    """Ventana con el detalle de una zona; se actualiza cada segundo."""
    with ui.dialog() as dialogo, ui.card().classes("w-[28rem] gap-2"):

        @ui.refreshable
        def contenido() -> None:
            zona = next((z for z in invernadero.instantanea(usuario.huerto) if z["id"] == zona_id), None)
            if zona is None:
                return

            ui.label(f"{zona['emoji']} {zona['nombre']} ({zona['cultivo']})").classes("text-xl font-bold")
            normal = zona["estado"] == "Normal"
            ui.badge(zona["estado"], color="green" if normal else "red").classes("text-base")
            ui.separator()

            for variable in zona["lecturas"]:
                _fila_variable(zona, variable)

            horario = invernadero.horario_iluminacion(usuario.huerto)
            ui.label(
                f"Horario de iluminación: {horario['inicio']} – {horario['fin']} "
                f"({'dentro' if horario['en_horario'] else 'fuera'} de horario)"
            ).classes("text-sm text-gray-500")

            ui.separator()
            ui.label("Dispositivos").classes("font-bold")
            for a in zona["actuadores"]:
                activo = a["estado"] == "Activo"
                if a["nombre"] == "Riego":
                    texto = f"Riego {plano.texto_estado_riego(a)}"
                elif a["nombre"] == "Iluminación":
                    texto = f"Iluminación: {a['estado']}" + (
                        "" if activo or zona["en_horario"] else " (fuera de horario)")
                else:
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

        def confirmar_eliminar() -> None:
            nombre = invernadero.nombre_zona(zona_id)
            with ui.dialog() as confirmacion, ui.card().classes("gap-3"):
                ui.label(f"¿Eliminar la zona «{nombre}»?").classes("text-lg font-bold")
                ui.label("Se borrarán también sus lecturas y sus alarmas.").classes("text-gray-600")

                def eliminar() -> None:
                    try:
                        invernadero.eliminar_zona(usuario, zona_id)
                    except InvernaderoError as error:
                        ui.notify(str(error), type="negative")
                        return
                    ui.notify(f"Zona «{nombre}» eliminada", type="positive")
                    confirmacion.close()
                    dialogo.close()

                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Cancelar", on_click=confirmacion.close).props("flat")
                    ui.button("Eliminar", icon="delete", on_click=eliminar).props("color=negative")
            confirmacion.open()

        with ui.row().classes("w-full justify-end gap-2"):
            if usuario.puede(CONFIGURAR):
                ui.button("Eliminar zona", icon="delete", on_click=confirmar_eliminar) \
                    .props("flat color=negative")
            if usuario.puede(FORZAR_RIEGO):
                ui.button("Forzar riego", icon="water_drop", on_click=regar)
            ui.button("Cerrar", on_click=dialogo.close).props("flat")

    dialogo.on("hide", timer.cancel)
    dialogo.open()


def _dibujo(usuario) -> str:
    huerto = usuario.huerto
    return plano.svg_plano(invernadero.instantanea(huerto), invernadero.posiciones_zonas(huerto),
                           invernadero.horario_iluminacion(huerto))


def _dialogo_anadir(usuario, al_crear) -> None:
    """Ventana para elegir un cultivo del catálogo y crear una zona nueva."""
    catalogo = {c["nombre"]: c for c in invernadero.catalogo()}
    opciones = {nombre: f"{c['emoji']} {nombre}" for nombre, c in catalogo.items()}
    primero = next(iter(opciones))
    ultimo_por_defecto = {"nombre": primero}

    with ui.dialog() as dialogo, ui.card().classes("w-[26rem] gap-3"):
        ui.label("Añadir una zona a tu huerto").classes("text-xl font-bold")
        cultivo = ui.select(opciones, value=primero, label="¿Qué quieres plantar?").classes("w-full")
        nombre = ui.input("Nombre de la zona", value=primero).classes("w-full")
        ideal = ui.label().classes("text-sm text-gray-500")

        def mostrar_ideal() -> None:
            c = catalogo[cultivo.value]
            ideal.set_text(
                f"Condiciones ideales: {c['temp'][0]:g}–{c['temp'][1]:g} °C · "
                f"humedad {c['hum'][0]:g}–{c['hum'][1]:g} % · "
                f"luz {c['luz'][0]:,.0f}–{c['luz'][1]:,.0f} lux".replace(",", "."))

        def al_cambiar_cultivo() -> None:
            if nombre.value in ("", ultimo_por_defecto["nombre"]):
                nombre.set_value(cultivo.value)  # sugiere el nombre del cultivo
            ultimo_por_defecto["nombre"] = cultivo.value
            mostrar_ideal()

        cultivo.on_value_change(al_cambiar_cultivo)
        mostrar_ideal()

        def crear() -> None:
            try:
                invernadero.anadir_zona(usuario, nombre.value, cultivo.value)
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")
                return
            ui.notify("Zona añadida a tu huerto", type="positive")
            dialogo.close()
            al_crear()

        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat")
            ui.button("Añadir zona", icon="add", on_click=crear)
    dialogo.open()


@ui.page("/")
def panel() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return
    puede_mover = usuario.puede(CONFIGURAR)
    plano.preparar_pagina(editable=puede_mover)

    with marco(f"Huerto de {usuario.huerto}", usuario):
        with ui.card().classes("w-full gap-2") as bienvenida:
            ui.label("🌱 ¡Bienvenido a tu huerto!").classes("text-xl font-bold")
            ui.label("Todavía no tienes ninguna zona. Añade la primera eligiendo qué quieres "
                     "plantar: el sistema simulará sus sensores y cuidará el cultivo.")
            if usuario.puede(CONFIGURAR):
                ui.button("Añadir mi primera zona", icon="add",
                          on_click=lambda: _dialogo_anadir(usuario, refrescar))
        bienvenida.set_visibility(not invernadero.zonas_de(usuario.huerto))

        with ui.element("div").classes("plano-visor w-full"):
            with ui.element("div").classes("plano-lienzo"):
                dibujo = ui.html(_dibujo(usuario), sanitize=False)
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

        ayuda = (
            "Pulsa una zona para ver su detalle. Ctrl (⌘ en Mac) + rueda del ratón para el zoom; "
            "arrastra el fondo para mover el plano."
        )
        if puede_mover:
            ayuda += " Como administrador, arrastra una zona para recolocarla: la posición se guarda."
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(ayuda).classes("text-sm text-gray-500")
            with ui.row().classes("gap-1"):
                if puede_mover:
                    ui.button("Añadir zona", icon="add",
                              on_click=lambda: _dialogo_anadir(usuario, refrescar)).props("outline dense")
                    ui.button("Restablecer posiciones", icon="restart_alt",
                              on_click=lambda: restablecer()).props("flat dense")

    def mover(e) -> None:
        try:
            invernadero.mover_zona(usuario, e.args["id"], e.args["x"], e.args["y"])
        except (InvernaderoError, ValueError) as error:
            ui.notify(str(error), type="negative")

    def restablecer() -> None:
        try:
            invernadero.restablecer_posiciones(usuario)
        except InvernaderoError as error:
            ui.notify(str(error), type="negative")
        else:
            ui.notify("Posiciones restablecidas", type="positive")
            refrescar()

    def refrescar() -> None:
        dibujo.set_content(_dibujo(usuario))
        bienvenida.set_visibility(not invernadero.zonas_de(usuario.huerto))

    ui.on("zona_click", lambda e: _abrir_detalle(e.args["id"], usuario))
    ui.on("zona_mover", mover)
    ui.timer(1.0, refrescar)


@ui.page("/historial")
def historial() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    zonas = {zona["id"]: f"{zona['emoji']} {zona['nombre']}"
             for zona in invernadero.instantanea(usuario.huerto)}
    variables = {"temperatura": "Temperatura", "humedad": "Humedad", "luz": "Luz"}
    unidades = {"temperatura": "°C", "humedad": "%", "luz": "lux"}

    with marco("Histórico de lecturas", usuario):
        if not zonas:
            ui.label("Tu huerto aún no tiene zonas. Añade una desde el Panel para ver sus lecturas.")
            return
        with ui.row().classes("gap-4"):
            zona = ui.select(zonas, value=next(iter(zonas)), label="Zona")
            variable = ui.select(variables, value="temperatura", label="Variable")

        @ui.refreshable
        def dibujar_grafica() -> None:
            lecturas = invernadero.lecturas(usuario, zona.value, variable.value, n=120)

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
            filas = invernadero.alarmas(usuario.huerto, solo_abiertas=not mostrar_recientes.value)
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

        def revisar_alarmas() -> None:
            filas = invernadero.alarmas(usuario.huerto, solo_abiertas=not mostrar_recientes.value)
            if filas != consulta_anterior:
                mostrar_alarmas.refresh()

        if usuario.puede(SIMULAR):
            pruebas = {
                "temperatura": ("Temperatura", 12),
                "humedad": ("Humedad", 15),
                "luz": ("Luz", -40000),  # sombra total: ni la lámpara llega al mínimo
            }
            zonas = {}
            variables_por_zona = {}
            for zona in invernadero.instantanea(usuario.huerto):
                variables = {
                    variable: nombre
                    for variable, (nombre, _) in pruebas.items()
                    if variable in zona["lecturas"]
                }
                if variables:
                    zonas[zona["id"]] = f"{zona['emoji']} {zona['nombre']}"
                    variables_por_zona[zona["id"]] = variables

            if zonas:
                primera_zona = next(iter(zonas))
                variables_iniciales = variables_por_zona[primera_zona]

                def ajustar_prueba(*, restablecer: bool = False) -> None:
                    variable = variable_prueba.value
                    delta = 0 if restablecer else pruebas[variable][1]
                    try:
                        invernadero.simular(
                            usuario, zona_prueba.value, variable, delta,
                            gradual=not restablecer,
                        )
                    except InvernaderoError as error:
                        ui.notify(str(error), type="negative")

                with ui.row().classes("w-full items-center gap-2"):
                    zona_prueba = ui.select(
                        zonas, value=primera_zona, label="Zona de prueba",
                    ).classes("w-48")
                    variable_prueba = ui.select(
                        variables_iniciales,
                        value=next(iter(variables_iniciales)),
                        label="Variable",
                    ).classes("w-40")
                    ui.button(
                        "Simular prueba", icon="science", on_click=lambda: ajustar_prueba(),
                    ).props("outline")
                    ui.button(
                        "Restablecer lectura", icon="restart_alt",
                        on_click=lambda: ajustar_prueba(restablecer=True),
                    ).props("flat")

                lectura_prueba = ui.label()

                def actualizar_lectura() -> None:
                    variable = variable_prueba.value
                    zona = next(
                        (z for z in invernadero.instantanea(usuario.huerto) if z["id"] == zona_prueba.value),
                        None,
                    )
                    if zona is None or variable not in zona["lecturas"]:
                        lectura_prueba.set_text("Lectura no disponible.")
                        return

                    valor, unidad = zona["lecturas"][variable]
                    minimo, maximo = zona["rangos"][variable]
                    actual = "—" if valor is None else f"{valor:g} {unidad}"
                    if variable == "luz" and valor is not None:
                        actual = f"{valor:,.0f} {unidad}".replace(",", ".")
                    nombre = pruebas[variable][0]
                    lectura_prueba.set_text(
                        f"{nombre} actual: {actual} · Rango ideal: {minimo:g}–{maximo:g} {unidad}"
                    )

                def cambiar_zona() -> None:
                    variables = variables_por_zona[zona_prueba.value]
                    variable = variable_prueba.value
                    if variable not in variables:
                        variable = next(iter(variables))
                    variable_prueba.set_options(variables, value=variable)
                    actualizar_lectura()

                zona_prueba.on_value_change(cambiar_zona)
                variable_prueba.on_value_change(actualizar_lectura)
                actualizar_lectura()
                ui.timer(1.0, actualizar_lectura)

        mostrar_recientes.on_value_change(mostrar_alarmas.refresh)
        actualizar.on_click(mostrar_alarmas.refresh)
        mostrar_alarmas()
        ui.timer(1.0, revisar_alarmas)


@ui.page("/programacion")
def programacion() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return
    if not usuario.puede(CONFIGURAR):
        ui.navigate.to("/")
        return

    luz = invernadero.horario_iluminacion(usuario.huerto)
    riego = invernadero.programa_riego(usuario.huerto)

    with marco("Programación del funcionamiento", usuario):
        # --- Iluminación ---
        with ui.card().classes("w-full gap-3"):
            ui.label("💡 Horario de iluminación").classes("text-lg font-bold")
            ui.label(
                "Las lámparas solo se encienden dentro de este horario, y únicamente "
                "cuando falta luz. Fuera de horario la oscuridad es normal y no genera alarmas."
            ).classes("text-gray-600")

            with ui.row().classes("items-center gap-4"):
                inicio = ui.input("Hora de inicio", value=luz["inicio"]).props("type=time")
                fin = ui.input("Hora de fin", value=luz["fin"]).props("type=time")

            estado_luz = ui.label().classes("text-sm text-gray-500")

            def mostrar_luz() -> None:
                h = invernadero.horario_iluminacion(usuario.huerto)
                estado_luz.set_text(
                    f"Horario guardado: {h['inicio']} – {h['fin']} · "
                    f"ahora mismo estamos {'dentro' if h['en_horario'] else 'fuera'} del horario."
                )

            def guardar_luz() -> None:
                try:
                    invernadero.configurar_horario(usuario, inicio.value, fin.value)
                except InvernaderoError as error:
                    ui.notify(str(error), type="negative")
                else:
                    ui.notify("Horario de iluminación guardado", type="positive")
                mostrar_luz()

            ui.button("Guardar horario", icon="save", on_click=guardar_luz)
            mostrar_luz()
            ui.timer(5.0, mostrar_luz)

        # --- Riego programado ---
        with ui.card().classes("w-full gap-3"):
            ui.label("🚿 Riego programado").classes("text-lg font-bold")
            ui.label(
                "Además del riego automático cuando la humedad baja, cada zona se riega a estas "
                "horas del día durante unos segundos (riego de mantenimiento)."
            ).classes("text-gray-600")

            with ui.row().classes("items-center gap-4"):
                horas = ui.input("Horas de riego (HH:MM, separadas por comas)",
                                 value=riego["horas"]).classes("w-80")
                duracion = ui.number("Duración (segundos)", value=riego["duracion"],
                                     min=1, max=60, step=1, format="%d").classes("w-48")

            estado_riego = ui.label().classes("text-sm text-gray-500")

            def mostrar_riego() -> None:
                r = invernadero.programa_riego(usuario.huerto)
                estado_riego.set_text(
                    f"Programa guardado: {r['horas'] or 'sin horas'} · {r['duracion']} s por riego.")

            def guardar_riego() -> None:
                try:
                    invernadero.configurar_riego(usuario, horas.value, duracion.value)
                except InvernaderoError as error:
                    ui.notify(str(error), type="negative")
                else:
                    ui.notify("Programa de riego guardado", type="positive")
                mostrar_riego()

            ui.button("Guardar programa de riego", icon="save", on_click=guardar_riego)
            mostrar_riego()
