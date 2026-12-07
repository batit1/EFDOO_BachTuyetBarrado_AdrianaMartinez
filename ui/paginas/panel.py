"""Panel principal: plano interactivo del invernadero."""

import json
from datetime import datetime
from urllib.parse import urlencode

from nicegui import ui

from auth.usuarios import CONFIGURAR, FORZAR_RIEGO, RECONOCER_ALARMA, SIMULAR
from core.excepciones import InvernaderoError
from ui import plano
from ui.contexto import invernadero
from ui.marco import marco
from ui.presentacion import estado_variable, opciones_historial, resumen_huerto
from ui.sesion import exigir_sesion


def _fila_variable(zona: dict, variable: str) -> None:
    valor, unidad = zona["lecturas"][variable]
    minimo, maximo = zona["rangos"][variable]
    texto, icono, color = estado_variable(zona, variable)

    with ui.row().classes("items-center justify-between w-full"):
        ui.label("Luz" if variable == "luz" else variable.capitalize()).classes("font-bold")
        ui.label("—" if valor is None else f"{valor:g} {unidad}")
        ui.label(f"ideal: {minimo:g}–{maximo:g} {unidad}").classes("text-sm texto-secundario")
        with ui.row().classes("items-center gap-1"):
            ui.icon(icono, color=color)
            ui.label(texto).classes("text-sm")


def _abrir_detalle(zona_id: str, usuario) -> None:
    """Ventana con el detalle de una zona; se actualiza cada segundo."""
    with ui.dialog() as dialogo, ui.card().classes("w-full max-w-lg gap-2"):

        @ui.refreshable
        def contenido() -> None:
            zona = next((z for z in invernadero.instantanea(usuario.huerto) if z["id"] == zona_id), None)
            if zona is None:
                ui.label("Esta zona ya no está disponible. Puedes cerrar su detalle.")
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
            ).classes("text-sm texto-secundario")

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
                ui.label("Se borrarán también sus lecturas y sus alarmas.").classes("texto-secundario")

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
            ui.button("Ver histórico", icon="show_chart",
                      on_click=lambda: ui.navigate.to("/historial?" + urlencode({"zona": zona_id}))) \
                .props("outline")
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

    with ui.dialog() as dialogo, ui.card().classes("w-full max-w-md gap-3"):
        ui.label("Añadir una zona a tu huerto").classes("text-xl font-bold")
        cultivo = ui.select(opciones, value=primero, label="¿Qué quieres plantar?").classes("w-full")
        nombre = ui.input("Nombre de la zona", value=primero).classes("w-full")
        ideal = ui.label().classes("text-sm texto-secundario")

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


@ui.page("/", title="Panel · Invernadero")
def panel() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return
    puede_mover = usuario.puede(CONFIGURAR)
    plano.preparar_pagina(editable=puede_mover)

    with marco(f"Huerto de {usuario.huerto}", usuario):
        with ui.card().classes("w-full gap-2"):
            resumen_titulo = ui.label().classes("text-xl font-bold").props('role="status"')
            resumen_detalle = ui.label().classes("texto-secundario")
            pendientes = ui.button("Ver alarmas pendientes", icon="notifications",
                                   on_click=lambda: ui.navigate.to("/alarmas")).props("outline")
        with ui.row().classes("w-full items-center justify-between gap-2"):
            contador_zonas = ui.label().classes("text-lg font-bold")
            anadir = None
            if puede_mover:
                anadir = ui.button("Añadir zona", icon="add",
                                   on_click=lambda: _dialogo_anadir(usuario, refrescar))
        limite_zonas = ui.label().classes("texto-secundario text-sm")

        with ui.card().classes("w-full gap-2") as bienvenida:
            ui.label("🌱 ¡Bienvenido a tu huerto!").classes("text-xl font-bold")
            ui.label("Todavía no tienes ninguna zona. Añade la primera eligiendo qué quieres "
                     "plantar: el sistema simulará sus sensores y cuidará el cultivo.")
        bienvenida.set_visibility(not invernadero.instantanea(usuario.huerto))

        with ui.element("div").classes("plano-visor w-full"):
            with ui.element("div").classes("plano-lienzo"):
                ui.html(_dibujo(usuario), sanitize=False)
            with ui.column().classes("absolute-top-right q-ma-sm gap-1").style("z-index: 10"):
                ui.button(
                    icon="add", on_click=lambda: ui.run_javascript("planoZoom(1.25)")
                ).props('round dense color=primary aria-label="Acercar plano"').tooltip("Acercar plano")
                ui.button(
                    icon="remove", on_click=lambda: ui.run_javascript("planoZoom(0.8)")
                ).props('round dense color=primary aria-label="Alejar plano"').tooltip("Alejar plano")
                ui.button(
                    icon="center_focus_strong",
                    on_click=lambda: ui.run_javascript("planoReset()"),
                ).props('round dense color=primary aria-label="Centrar plano"').tooltip("Centrar plano")

        ayuda = (
            "Pulsa una zona para ver su detalle. Ctrl (⌘ en Mac) + rueda del ratón para el zoom; "
            "arrastra el fondo para mover el plano."
        )
        if puede_mover:
            ayuda += " Como administrador, arrastra una zona para recolocarla: la posición se guarda."
        with ui.expansion("Cómo usar el plano", icon="help_outline").classes("w-full"):
            ui.label(ayuda).classes("text-sm texto-secundario")
            ui.label("Con teclado: Tab selecciona una zona; Enter o espacio abre su detalle.") \
                .classes("text-sm texto-secundario")
            if puede_mover:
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
        zonas = invernadero.instantanea(usuario.huerto)
        resumen = resumen_huerto(zonas, invernadero.alarmas(usuario.huerto, solo_abiertas=True))
        resumen_titulo.set_text(resumen["titulo"])
        resumen_detalle.set_text(resumen["detalle"])
        resumen_titulo.classes("resumen-alerta" if resumen["atencion"] else "resumen-correcto",
                               remove="resumen-correcto" if resumen["atencion"] else "resumen-alerta")
        pendientes.set_text(f"Ver alarmas pendientes ({resumen['pendientes']})")
        pendientes.set_visibility(resumen["pendientes"] > 0)
        capacidad = invernadero.capacidad_zonas(usuario.huerto)
        contador_zonas.set_text(f"Zonas: {capacidad['actuales']} de {capacidad['maximo']}")
        limite_zonas.set_text(capacidad["motivo"])
        limite_zonas.set_visibility(bool(capacidad["motivo"]) and puede_mover)
        if anadir is not None:
            anadir.set_enabled(capacidad["puede_anadir"])
        bienvenida.set_visibility(not zonas)
        svg = plano.svg_plano(zonas, invernadero.posiciones_zonas(usuario.huerto),
                              invernadero.horario_iluminacion(usuario.huerto))
        ui.run_javascript(f"window.actualizarPlano({json.dumps(svg)})")

    ui.on("zona_click", lambda e: _abrir_detalle(e.args["id"], usuario))
    ui.on("zona_mover", mover)
    refrescar()
    ui.timer(1.0, refrescar)


@ui.page("/historial", title="Histórico · Invernadero")
def historial(zona: str = "") -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    solicitada = zona
    zonas = {z["id"]: f"{z['emoji']} {z['nombre']}" for z in invernadero.instantanea(usuario.huerto)}
    variables = {"temperatura": "Temperatura", "humedad": "Humedad", "luz": "Luz"}
    unidades = {"temperatura": "°C", "humedad": "%", "luz": "lux"}

    with marco("Histórico de lecturas", usuario, "/historial"):
        if not zonas:
            ui.label("Tu huerto aún no tiene zonas. Añade una desde el Panel para ver sus lecturas.")
            ui.button("Ir al panel", on_click=lambda: ui.navigate.to("/"))
            return
        if solicitada and solicitada not in zonas:
            ui.label("La zona del enlace no está disponible en tu huerto. Selecciona otra.") \
                .props('role="status"')
        with ui.row().classes("w-full items-center gap-4"):
            selector_zona = ui.select(zonas, value=solicitada if solicitada in zonas else next(iter(zonas)),
                                      label="Zona").classes("w-full sm:w-64")
            variable = ui.select(variables, value="temperatura", label="Variable").classes("w-full sm:w-48")
            actualizar = ui.button("Actualizar", icon="refresh").props("outline")

        esperando = False

        @ui.refreshable
        def dibujar_grafica() -> None:
            nonlocal esperando
            esperando = False
            actuales = {z["id"]: z for z in invernadero.instantanea(usuario.huerto)}
            seleccionada = actuales.get(selector_zona.value)
            selector_zona.set_options({id_zona: f"{z['emoji']} {z['nombre']}"
                                       for id_zona, z in actuales.items()})
            if seleccionada is None:
                ui.label("Esta zona ya no está disponible. Selecciona otra o vuelve al panel.")
                return
            try:
                lecturas = invernadero.lecturas(usuario, selector_zona.value, variable.value, n=120)
            except InvernaderoError as error:
                ui.label(str(error))
                return

            rango = seleccionada["rangos"][variable.value]
            ui.label(f"{seleccionada['cultivo']} · Rango ideal: {rango[0]:g}–{rango[1]:g} "
                     f"{unidades[variable.value]} (franja verde)").classes("texto-secundario text-sm")
            if variable.value == "luz":
                ui.label("Fuera del horario de iluminación, la oscuridad es esperada.") \
                    .classes("texto-secundario text-sm")

            if not lecturas:
                esperando = True
                ui.label("Esperando las primeras lecturas. Se reintentará automáticamente cada 2 segundos.") \
                    .props('role="status"')
                return

            ui.echart(opciones_historial(lecturas, variables[variable.value],
                                         unidades[variable.value], rango)).classes("w-full h-80")
            ui.label(f"Última lectura: {lecturas[-1]['ts'].replace('T', ' ')}") \
                .classes("texto-secundario text-sm")

        selector_zona.on_value_change(dibujar_grafica.refresh)
        variable.on_value_change(dibujar_grafica.refresh)
        actualizar.on_click(dibujar_grafica.refresh)
        dibujar_grafica()
        ui.timer(2.0, lambda: dibujar_grafica.refresh() if esperando else None)


@ui.page("/alarmas", title="Alarmas · Invernadero")
def alarmas() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    with marco("Alarmas", usuario, "/alarmas"):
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

                    ui.label(f"{fila['zona']} · {fecha}").classes("text-sm texto-secundario")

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

        mostrar_recientes.on_value_change(mostrar_alarmas.refresh)
        actualizar.on_click(mostrar_alarmas.refresh)
        mostrar_alarmas()
        ui.timer(1.0, revisar_alarmas)

        if usuario.puede(SIMULAR):
            with ui.expansion("Herramientas de simulación", icon="science").classes("w-full"):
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


@ui.page("/programacion", title="Programación · Invernadero")
def programacion() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return
    if not usuario.puede(CONFIGURAR):
        ui.navigate.to("/")
        return

    luz = invernadero.horario_iluminacion(usuario.huerto)
    riego = invernadero.programa_riego(usuario.huerto)
    horas_elegidas = [h.strip() for h in riego["horas"].split(",") if h.strip()]
    guardado_luz = (luz["inicio"], luz["fin"])
    guardado_riego = (tuple(horas_elegidas), riego["duracion"])
    ui.add_head_html("""<script>
      window.cambiosSinGuardar = false;
      window.addEventListener('beforeunload', e => {
        if (window.cambiosSinGuardar) { e.preventDefault(); e.returnValue = ''; }
      });
    </script>""")

    with marco("Programación del funcionamiento", usuario, "/programacion"):
        aviso = ui.label("Tienes cambios sin guardar.").classes("text-orange-9 font-bold") \
            .props('role="status"')
        aviso.set_visibility(False)

        def revisar_cambios() -> None:
            luz_pendiente = (inicio.value, fin.value) != guardado_luz
            riego_pendiente = (tuple(horas_elegidas), duracion.value) != guardado_riego
            pendiente = luz_pendiente or riego_pendiente or bool(nueva_hora.value)
            aviso.set_visibility(pendiente)
            guardar_horario.set_enabled(luz_pendiente)
            guardar_programa.set_enabled(riego_pendiente and not nueva_hora.value)
            ui.run_javascript(f"window.cambiosSinGuardar = {json.dumps(pendiente)}")

        # --- Iluminación ---
        with ui.card().classes("w-full gap-3"):
            ui.label("💡 Horario de iluminación").classes("text-lg font-bold")
            ui.label(
                "Las lámparas solo se encienden dentro de este horario, y únicamente "
                "cuando falta luz. Fuera de horario la oscuridad es normal y no genera alarmas."
            ).classes("texto-secundario")

            with ui.row().classes("items-center gap-4"):
                inicio = ui.input("Hora de inicio", value=luz["inicio"]).props("type=time").classes("w-40")
                fin = ui.input("Hora de fin", value=luz["fin"]).props("type=time").classes("w-40")

            estado_luz = ui.label().classes("text-sm texto-secundario")

            def mostrar_luz() -> None:
                h = invernadero.horario_iluminacion(usuario.huerto)
                estado_luz.set_text(
                    f"Horario guardado: {h['inicio']} – {h['fin']} · "
                    f"ahora mismo estamos {'dentro' if h['en_horario'] else 'fuera'} del horario."
                )

            def guardar_luz() -> None:
                nonlocal guardado_luz
                if not inicio.value or not fin.value:
                    ui.notify("Indica una hora de inicio y otra de fin.", type="warning")
                    return
                try:
                    invernadero.configurar_horario(usuario, inicio.value, fin.value)
                except InvernaderoError as error:
                    ui.notify(str(error), type="negative")
                else:
                    guardado_luz = (inicio.value, fin.value)
                    ui.notify("Horario de iluminación guardado", type="positive")
                mostrar_luz()
                revisar_cambios()

            guardar_horario = ui.button("Guardar horario", icon="save", on_click=guardar_luz)
            mostrar_luz()
            ui.timer(5.0, mostrar_luz)

        # --- Riego programado ---
        with ui.card().classes("w-full gap-3"):
            ui.label("🚿 Riego programado").classes("text-lg font-bold")
            ui.label(
                "Además del riego automático cuando la humedad baja, cada zona se riega a estas "
                "horas del día durante unos segundos (riego de mantenimiento)."
            ).classes("texto-secundario")

            @ui.refreshable
            def mostrar_horas() -> None:
                with ui.row().classes("items-center gap-2"):
                    for hora in horas_elegidas:
                        with ui.chip(hora, icon="schedule", text_color="white"):
                            ui.button(icon="close", on_click=lambda h=hora: quitar_hora(h)) \
                                .props(f'flat round dense color=white size=sm aria-label="Quitar riego de las {hora}"') \
                                .tooltip(f"Quitar {hora}")
                    if not horas_elegidas:
                        ui.label("Sin riegos programados. El riego automático sigue funcionando.") \
                            .classes("texto-secundario text-sm")

            def quitar_hora(hora: str) -> None:
                horas_elegidas.remove(hora)
                mostrar_horas.refresh()
                revisar_cambios()

            def anadir_hora() -> None:
                try:
                    hora = datetime.strptime(nueva_hora.value or "", "%H:%M").strftime("%H:%M")
                except ValueError:
                    ui.notify("Selecciona una hora válida.", type="warning")
                    return
                if hora in horas_elegidas:
                    ui.notify("Esa hora ya está añadida.", type="info")
                    return
                horas_elegidas.append(hora)
                horas_elegidas.sort()
                nueva_hora.set_value("")
                mostrar_horas.refresh()
                revisar_cambios()

            mostrar_horas()
            with ui.row().classes("w-full items-center gap-4"):
                nueva_hora = ui.input("Añadir hora de riego").props("type=time step=60").classes("w-48") \
                    .on("keydown.enter", anadir_hora)
                ui.button("Añadir hora", icon="add", on_click=anadir_hora).props("outline")
                duracion = ui.number("Duración (segundos)", value=riego["duracion"],
                                     min=1, max=60, step=1, format="%d").classes("w-48")
            ui.label("Selecciona una hora, pulsa Añadir hora y después guarda el programa.") \
                .classes("texto-secundario text-sm")
            ui.button("Vaciar selector de hora", on_click=lambda: nueva_hora.set_value("")) \
                .props("flat dense").bind_visibility_from(nueva_hora, "value")

            estado_riego = ui.label().classes("text-sm texto-secundario")

            def mostrar_riego() -> None:
                r = invernadero.programa_riego(usuario.huerto)
                estado_riego.set_text(
                    f"Programa guardado: {r['horas'] or 'sin horas'} · {r['duracion']} s por riego.")

            def guardar_riego() -> None:
                nonlocal guardado_riego
                if nueva_hora.value:
                    ui.notify("Añade la hora seleccionada o vacía el selector antes de guardar.", type="warning")
                    return
                if duracion.value is None or not 1 <= duracion.value <= 60 or duracion.value != int(duracion.value):
                    ui.notify("La duración debe ser un número entero entre 1 y 60 segundos.", type="warning")
                    return
                try:
                    invernadero.configurar_riego(usuario, ", ".join(horas_elegidas), duracion.value)
                except InvernaderoError as error:
                    ui.notify(str(error), type="negative")
                else:
                    guardado_riego = (tuple(horas_elegidas), duracion.value)
                    ui.notify("Programa de riego guardado", type="positive")
                mostrar_riego()
                revisar_cambios()

            guardar_programa = ui.button("Guardar programa de riego", icon="save", on_click=guardar_riego)
            mostrar_riego()

        for campo in (inicio, fin, nueva_hora, duracion):
            campo.on_value_change(revisar_cambios)
        revisar_cambios()
