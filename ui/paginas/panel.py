"""Panel principal: plano interactivo del invernadero."""

import json
import time
from datetime import datetime
from urllib.parse import urlencode

from nicegui import app, ui

from core.excepciones import InvernaderoError
from ui import plano
from ui.contexto import invernadero
from ui import eliminacion
from ui.exportacion import csv_exportar, pdf_historial
from ui.marco import marco
from ui.presentacion import (estado_variable, minigrafica, motivo_alerta,
                             opciones_historial, resumen_huerto)
from ui.sesion import exigir_sesion


def _fila_variable(zona: dict, variable: str):
    valor, unidad = zona["lecturas"][variable]
    minimo, maximo = zona["rangos"][variable]
    texto, icono, color = estado_variable(zona, variable)

    with ui.row().classes("items-center justify-between w-full"):
        ui.label("Luz" if variable == "luz" else variable.capitalize()).classes("font-bold")
        lectura = ui.label("—" if valor is None else f"{valor:g} {unidad}")
        ui.label(f"ideal: {minimo:g}–{maximo:g} {unidad}").classes("text-sm texto-secundario")
        with ui.row().classes("items-center gap-1"):
            simbolo = ui.icon(icono, color=color)
            estado = ui.label(texto).classes("text-sm")

    def actualizar(nueva: dict) -> None:
        valor_nuevo, unidad_nueva = nueva["lecturas"][variable]
        texto_nuevo, icono_nuevo, color_nuevo = estado_variable(nueva, variable)
        lectura.set_text("—" if valor_nuevo is None else f"{valor_nuevo:g} {unidad_nueva}")
        simbolo.name = icono_nuevo
        simbolo.set_text_color(color_nuevo)
        estado.set_text(texto_nuevo)

    return actualizar


def _texto_actuador(actuador: dict, zona: dict) -> str:
    activo = actuador["estado"] == "Activo"
    if actuador["nombre"] == "Riego":
        texto = f"Riego {plano.texto_estado_riego(actuador)}"
    elif actuador["nombre"] == "Iluminación":
        texto = f"Iluminación: {actuador['estado']}" + (
            "" if activo or zona["en_horario"] else " (fuera de horario)")
    else:
        texto = f"{actuador['nombre']}: {actuador['estado']}"
    texto += f" · {actuador['modo']}"
    if actuador["caduca"]:
        texto += f" hasta {actuador['caduca'].replace('T', ' ')[:16]}"
    return texto


def _abrir_detalle(zona_id: str, usuario, al_eliminar=None) -> None:
    """Ventana con el detalle de una zona; se actualiza cada segundo."""
    with ui.dialog() as dialogo, ui.card().classes("w-full max-w-lg gap-2"):
        control_actual = {"actuador": None}
        with ui.dialog() as control, ui.card().classes("w-full max-w-sm gap-3"):
            titulo_control = ui.label().classes("text-lg font-bold")
            modo = ui.select({"AUTO": "Automático", "MANUAL": "Manual"},
                             value="AUTO", label="Modo").classes("w-full")
            encendido = ui.switch("Encendido", value=False)
            minutos = ui.number("Duración manual (minutos)", value=5, min=1, max=1440,
                                step=1).classes("w-full")

            def actualizar_campos() -> None:
                encendido.set_visibility(modo.value == "MANUAL")
                minutos.set_visibility(modo.value == "MANUAL")

            def guardar() -> None:
                actuador = control_actual["actuador"]
                try:
                    invernadero.configurar_actuador(
                        usuario, zona_id, actuador["id"], modo.value,
                        bool(encendido.value), float(minutos.value or 0) * 60,
                    )
                except (InvernaderoError, ValueError, TypeError) as error:
                    ui.notify(str(error), type="negative")
                    return
                ui.notify(f"{actuador['nombre']}: modo {modo.value}", type="positive")
                control.close()
                actualizar_detalle()

            modo.on_value_change(actualizar_campos)
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancelar", on_click=control.close).props("flat")
                ui.button("Guardar control", on_click=guardar)

        def configurar(actuador: dict) -> None:
            control_actual["actuador"] = actuador
            titulo_control.set_text(f"Control de {actuador['nombre']}")
            modo.set_value(actuador["modo"])
            encendido.set_value(actuador["estado"] == "Activo")
            minutos.set_value(5)
            actualizar_campos()
            control.open()

        def controlar(actuador_id: str) -> None:
            actual = next((z for z in invernadero.instantanea(usuario)
                           if z["id"] == zona_id), None)
            if actual is None:
                ui.notify("Esta zona ya no está disponible.", type="warning")
                return
            actuador = next((a for a in actual["actuadores"]
                             if a["id"] == actuador_id), None)
            if actuador is not None:
                configurar(actuador)

        zona = next((z for z in invernadero.instantanea(usuario) if z["id"] == zona_id), None)
        if zona is None:
            ui.label("Esta zona ya no está disponible.")
            return
        titulo_zona = f"{zona['emoji']} {zona['nombre']}"
        if zona["cultivo"].strip().lower() != zona["nombre"].strip().lower():
            titulo_zona += f" ({zona['cultivo']})"
        ui.label(titulo_zona).classes("text-xl font-bold")
        insignia = ui.badge(zona["estado"]).classes("text-base gt-xs")
        ui.separator()
        actualizar_variables = [_fila_variable(zona, variable) for variable in zona["lecturas"]]
        horario_label = ui.label().classes("text-sm texto-secundario")
        ui.separator()
        ui.label("Dispositivos").classes("font-bold")
        dispositivos = {}
        for actuador in zona["actuadores"]:
            activo = actuador["estado"] == "Activo"
            with ui.row().classes("items-center justify-between w-full gap-2"):
                simbolo = ui.icon("radio_button_checked" if activo else "radio_button_unchecked")
                etiqueta = ui.label(_texto_actuador(actuador, zona)).classes("grow")
                ui.button("Controlar", icon="tune",
                          on_click=lambda id_=actuador["id"]: controlar(id_)) \
                    .props(f'flat dense aria-label="Controlar {actuador["nombre"]}"')
            dispositivos[actuador["id"]] = (simbolo, etiqueta)

        def actualizar_detalle() -> None:
            actual = next((z for z in invernadero.instantanea(usuario) if z["id"] == zona_id), None)
            if actual is None:
                timer.cancel()
                dialogo.close()
                return
            normal = actual["estado"] == "Normal"
            insignia.set_text(actual["estado"])
            insignia.style("background:#176244;color:#fff" if normal else
                           "background:#a31e19;color:#fff")
            for actualizar in actualizar_variables:
                actualizar(actual)
            horario = invernadero.horario_iluminacion(usuario)
            horario_label.set_text(
                f"Horario de iluminación: {horario['inicio']} – {horario['fin']} "
                f"({'dentro' if horario['en_horario'] else 'fuera'} de horario)")
            for a in actual["actuadores"]:
                simbolo, etiqueta = dispositivos[a["id"]]
                simbolo.name = "radio_button_checked" if a["estado"] == "Activo" else "radio_button_unchecked"
                simbolo.set_text_color("red" if a["estado"] == "Averiado" else
                                      ("green" if a["estado"] == "Activo" else "grey"))
                etiqueta.set_text(_texto_actuador(a, actual))

        timer = ui.timer(1.0, actualizar_detalle)
        actualizar_detalle()

        def confirmar_eliminar() -> None:
            try:
                nombre = invernadero.nombre_zona(usuario, zona_id)
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")
                return
            with ui.dialog() as confirmacion, ui.card().classes("gap-3"):
                ui.label(f"¿Eliminar la zona «{nombre}»?").classes("text-lg font-bold")
                ui.label("Se borrarán también sus lecturas y sus alarmas.").classes("texto-secundario")

                def eliminar() -> None:
                    try:
                        eliminacion.programar(usuario, zona_id)
                    except InvernaderoError as error:
                        ui.notify(str(error), type="negative")
                        return
                    ui.notify(f"Zona «{nombre}» se eliminará en 10 segundos. Puedes deshacerlo.",
                              type="warning")
                    confirmacion.close()
                    dialogo.close()
                    if al_eliminar:
                        al_eliminar()

                with ui.row().classes("w-full justify-end gap-2"):
                    ui.button("Cancelar", on_click=confirmacion.close).props("flat")
                    ui.button("Eliminar", icon="delete", on_click=eliminar).props("color=negative")
            confirmacion.open()

        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Ver histórico", icon="show_chart",
                      on_click=lambda: ui.navigate.to("/historial?" + urlencode({"zona": zona_id}))) \
                .props("outline")
            ui.button("Eliminar zona", icon="delete", on_click=confirmar_eliminar) \
                .props("flat color=negative")
            ui.button("Cerrar", on_click=dialogo.close).props("flat")

    dialogo.on("hide", timer.cancel)
    dialogo.open()


def _dibujo(usuario) -> str:
    return plano.svg_plano(invernadero.instantanea(usuario), invernadero.posiciones_zonas(usuario),
                           invernadero.horario_iluminacion(usuario))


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


def _tour_bienvenida(usuario) -> None:
    vistos = set(app.storage.user.get("tour_usuarios_v1", []))
    if usuario.nombre in vistos:
        return
    pasos = [
        ("Tu huerto de un vistazo", "El resumen muestra zonas en rango, alarmas pendientes y equipos activos."),
        ("Explora el plano", "Pulsa una zona para consultar lecturas y controlar sus dispositivos. En móvil también verás tarjetas bajo el plano."),
        ("Atiende las alarmas", "La bandeja distingue avisos y alarmas críticas; puedes reconocerlas y consultar su evolución."),
        ("Consulta y programa", "Histórico muestra tendencias; Actividad guarda los cambios y Programación ajusta luz y riego."),
    ]
    indice = 0
    with ui.dialog() as dialogo, ui.card().classes("w-full max-w-sm gap-3"):
        progreso = ui.label().classes("texto-secundario text-sm")
        titulo = ui.label().classes("text-xl font-bold")
        descripcion = ui.label().classes("texto-secundario")

        def cerrar() -> None:
            vistos.add(usuario.nombre)
            app.storage.user["tour_usuarios_v1"] = sorted(vistos)
            dialogo.close()

        def avanzar() -> None:
            nonlocal indice
            indice += 1
            if indice >= len(pasos):
                cerrar()
            else:
                mostrar()

        def mostrar() -> None:
            progreso.set_text(f"Paso {indice + 1} de {len(pasos)}")
            titulo.set_text(pasos[indice][0])
            descripcion.set_text(pasos[indice][1])
            continuar.set_text("Terminar" if indice == len(pasos) - 1 else "Siguiente")

        with ui.row().classes("w-full justify-between gap-2"):
            ui.button("Saltar tour", on_click=cerrar).props("flat")
            continuar = ui.button("Siguiente", on_click=avanzar)
    mostrar()
    dialogo.open()


@ui.page("/", title="Panel · Invernadero")
def panel() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return
    plano.preparar_pagina(editable=True)
    estado_tarjetas = {"ts": 0.0, "render": 0.0, "ids": None,
                       "pendientes": None, "indicadores": {}}
    zonas_visibles = []
    alarmas_abiertas = []

    with marco(f"Huerto de {usuario.huerto}", usuario):
        with ui.card().classes("w-full gap-2"):
            resumen_titulo = ui.label().classes("text-xl font-bold").props('role="status"')
            resumen_detalle = ui.label().classes("texto-secundario")
            exterior = ui.label().classes("text-sm texto-secundario")
            pendientes = ui.button("Ver alarmas pendientes", icon="notifications",
                                   on_click=lambda: ui.navigate.to("/alarmas")).props("outline")
        with ui.row().classes("w-full gap-3"):
            with ui.card().classes("tarjeta-metrica gap-1"):
                ui.label("Zonas en rango").classes("texto-secundario text-sm")
                metrica_zonas = ui.label("—").classes("text-2xl font-bold").props('role="status"')
            with ui.card().classes("tarjeta-metrica gap-1"):
                ui.label("Alarmas pendientes").classes("texto-secundario text-sm")
                metrica_alarmas = ui.label("—").classes("text-2xl font-bold").props('role="status"')
            with ui.card().classes("tarjeta-metrica gap-1"):
                ui.label("Equipos activos").classes("texto-secundario text-sm")
                metrica_equipos = ui.label("—").classes("text-2xl font-bold").props('role="status"')
        with ui.row().classes("w-full items-center justify-between gap-2"):
            contador_zonas = ui.label().classes("text-lg font-bold")
            anadir = ui.button("Añadir zona", icon="add",
                               on_click=lambda: _dialogo_anadir(usuario, refrescar))
        limite_zonas = ui.label().classes("texto-secundario text-sm")

        with ui.card().classes("w-full gap-2") as bienvenida:
            ui.label("Añade tu primera zona").classes("text-xl font-bold")
            ui.label("Todavía no tienes ninguna zona. Añade la primera eligiendo qué quieres "
                     "plantar. Podrás ver sus lecturas y configurar el riego y la iluminación.")
            primera_zona = ui.button("Añade tu primera zona", icon="add",
                                     on_click=lambda: _dialogo_anadir(usuario, refrescar))
        bienvenida.set_visibility(not invernadero.instantanea(usuario))

        with ui.element("div").classes("plano-visor w-full"):
            with ui.element("div").classes("plano-lienzo"):
                ui.html(_dibujo(usuario), sanitize=False)
            with ui.column().classes("absolute-top-right q-ma-sm gap-1").style("z-index: 10"):
                ui.button(
                    icon="add", on_click=lambda: ui.run_javascript("planoZoom(1.25)")
                ).props('round dense color=primary aria-label="Acercar plano"').classes("gt-xs") \
                    .tooltip("Acercar plano")
                ui.button(
                    icon="remove", on_click=lambda: ui.run_javascript("planoZoom(0.8)")
                ).props('round dense color=primary aria-label="Alejar plano"').classes("gt-xs") \
                    .tooltip("Alejar plano")
                ui.button(
                    icon="center_focus_strong",
                    on_click=lambda: ui.run_javascript("planoReset()"),
                ).props('round dense color=primary aria-label="Centrar plano"').tooltip("Centrar plano")

        @ui.refreshable
        def avisos_eliminacion() -> None:
            pendientes_ids = eliminacion.pendientes(usuario)
            for zona in invernadero.instantanea(usuario):
                if zona["id"] not in pendientes_ids:
                    continue
                with ui.card().classes("w-full gap-2"):
                    ui.label(f"«{zona['nombre']}» se eliminará en unos segundos.") \
                        .classes("font-semibold")
                    ui.button("Deshacer eliminación", icon="undo",
                              on_click=lambda id_=zona["id"]: deshacer(id_)).props("outline")

        def deshacer(zona_id: str) -> None:
            if eliminacion.deshacer(usuario, zona_id):
                ui.notify("Eliminación cancelada", type="positive")
            refrescar()

        avisos_eliminacion()
        ui.label("Estado de las zonas · últimas 24 horas").classes("text-xl font-bold")
        esqueleto_zonas = ui.skeleton(type="rect").classes("w-full h-40")

        @ui.refreshable
        def tarjetas_zonas() -> None:
            if not zonas_visibles:
                return
            with ui.element("div").classes("grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 w-full"):
                for zona in zonas_visibles:
                    indicador = estado_tarjetas["indicadores"].get(zona["id"], {})
                    salud = indicador.get("salud")
                    motivo = motivo_alerta(zona, alarmas_abiertas)
                    alerta = zona["estado"] != "Normal" or any(
                        a["zona_id"] == zona["id"] and a["estado"] == "Activa"
                        for a in alarmas_abiertas)
                    with ui.card().classes("tarjeta-zona alerta w-full gap-2" if alerta else
                                           "tarjeta-zona w-full gap-2"):
                        with ui.row().classes("w-full items-center justify-between gap-2"):
                            ui.label(f"{zona['emoji']} {zona['nombre']}").classes("text-lg font-bold break-words")
                            ui.badge(zona["cultivo"], color="primary")
                        ui.label("Salud 24 h: sin datos" if salud is None else f"Salud 24 h: {salud} %") \
                            .classes("font-semibold")
                        if salud is not None:
                            with ui.element("div").classes("w-full").style(
                                    "height:8px;background:#d6e5d9;border-radius:8px;overflow:hidden") \
                                    .props(f'role="progressbar" aria-label="Salud de {zona["nombre"]}" '
                                           f'aria-valuenow="{salud}" aria-valuemin="0" aria-valuemax="100"'):
                                ui.element("div").style(
                                    f"width:{salud}%;height:100%;background:"
                                    f"{'#176244' if salud >= 80 else '#a31e19'}")
                        ui.html(minigrafica(indicador.get("temperatura", []),
                                            zona["rangos"]["temperatura"], zona["nombre"]), sanitize=False)
                        ui.label(motivo).classes("texto-secundario break-words")
                        ui.button("Ver detalle", icon="open_in_new",
                                  on_click=lambda id_=zona["id"]: _abrir_detalle(id_, usuario, refrescar)) \
                            .props(f'outline aria-label="Ver detalle de {zona["nombre"]}"')

        tarjetas_zonas()

        ayuda = (
            "Pulsa una zona para ver su detalle. Ctrl (⌘ en Mac) + rueda del ratón para el zoom; "
            "arrastra el fondo para mover el plano."
        )
        ayuda += " Arrastra una zona para recolocarla: la posición se guarda."
        with ui.expansion("Cómo usar el plano", icon="help_outline").classes("w-full"):
            ui.label(ayuda).classes("text-sm texto-secundario")
            ui.label("Con teclado: Tab selecciona una zona; Enter o espacio abre su detalle.") \
                .classes("text-sm texto-secundario")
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
        nonlocal zonas_visibles, alarmas_abiertas
        pendientes_ids = eliminacion.pendientes(usuario)
        zonas = [z for z in invernadero.instantanea(usuario) if z["id"] not in pendientes_ids]
        zonas_visibles = zonas
        clima = invernadero.clima_exterior()
        fenomenos = ", ".join(clima["eventos"]) or "sin eventos"
        exterior.set_text(
            f"Exterior: {clima['temperatura']:.1f} °C · humedad {clima['humedad']:.0f} % · "
            f"viento {clima['viento']:.1f} m/s · {fenomenos}"
        )
        alarmas_abiertas = invernadero.alarmas(usuario, solo_abiertas=True)
        resumen = resumen_huerto(zonas, alarmas_abiertas)
        resumen_titulo.set_text(resumen["titulo"])
        resumen_detalle.set_text(resumen["detalle"])
        resumen_titulo.classes("resumen-alerta" if resumen["atencion"] else "resumen-correcto",
                               remove="resumen-correcto" if resumen["atencion"] else "resumen-alerta")
        pendientes.set_text(f"Ver alarmas pendientes ({resumen['pendientes']})")
        pendientes.set_visibility(resumen["pendientes"] > 0)
        metrica_zonas.set_text(f"{sum(z['estado'] == 'Normal' and all(v[0] is not None for v in z['lecturas'].values()) for z in zonas)} / {len(zonas)}")
        metrica_alarmas.set_text(str(resumen["pendientes"]))
        metrica_equipos.set_text(str(sum(a["estado"] == "Activo" for z in zonas for a in z["actuadores"])))
        capacidad = invernadero.capacidad_zonas(usuario)
        contador_zonas.set_text(f"Zonas: {capacidad['actuales']} de {capacidad['maximo']}")
        limite_zonas.set_text(capacidad["motivo"])
        limite_zonas.set_visibility(bool(capacidad["motivo"]))
        anadir.set_enabled(capacidad["puede_anadir"])
        primera_zona.set_enabled(capacidad["puede_anadir"])
        bienvenida.set_visibility(not zonas)
        ids = tuple(z["id"] for z in zonas)
        cambio_zonas = ids != estado_tarjetas["ids"]
        if cambio_zonas or time.monotonic() - estado_tarjetas["ts"] >= 30:
            estado_tarjetas["indicadores"] = invernadero.indicadores_zonas(usuario)
            estado_tarjetas["ids"], estado_tarjetas["ts"] = ids, time.monotonic()
            esqueleto_zonas.set_visibility(False)
        if cambio_zonas or time.monotonic() - estado_tarjetas["render"] >= 5:
            tarjetas_zonas.refresh()
            estado_tarjetas["render"] = time.monotonic()
        if pendientes_ids != estado_tarjetas["pendientes"]:
            avisos_eliminacion.refresh()
            estado_tarjetas["pendientes"] = pendientes_ids
        svg = plano.svg_plano(zonas, invernadero.posiciones_zonas(usuario),
                              invernadero.horario_iluminacion(usuario))
        ui.run_javascript(f"window.actualizarPlano({json.dumps(svg)})")

    ui.on("zona_click", lambda e: _abrir_detalle(e.args["id"], usuario, refrescar))
    ui.on("zona_mover", mover)
    ui.timer(0.05, refrescar, once=True)
    ui.timer(1.0, refrescar)
    ui.timer(0.5, lambda: _tour_bienvenida(usuario), once=True)


@ui.page("/historial", title="Histórico · Invernadero")
def historial(zona: str = "") -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    zonas = {z["id"]: f"{z['emoji']} {z['nombre']}" for z in invernadero.instantanea(usuario)}
    variables = {"temperatura": "Temperatura", "humedad": "Humedad", "luz": "Luz"}
    unidades = {"temperatura": "°C", "humedad": "%", "luz": "lux"}
    periodos = {1: "1 hora", 24: "24 horas", 168: "7 días"}
    esperando = False

    with marco("Histórico de lecturas", usuario, "/historial"):
        if not zonas:
            with ui.card().classes("w-full estado-vacio gap-2"):
                ui.icon("show_chart", size="lg")
                ui.label("Aún no hay zonas para consultar.").classes("font-semibold")
                ui.button("Añadir mi primera zona", on_click=lambda: ui.navigate.to("/"))
            return
        if zona and zona not in zonas:
            ui.label("La zona del enlace no está disponible en tu huerto. Selecciona otra.") \
                .props('role="status"')
        with ui.card().classes("w-full gap-3"):
            with ui.row().classes("w-full items-end gap-3"):
                selector_zona = ui.select(zonas, value=zona if zona in zonas else next(iter(zonas)),
                                          label="Zona").classes("w-full sm:w-52")
                variable = ui.select(variables, value="temperatura", label="Variable") \
                    .classes("w-full sm:w-40")
                periodo = ui.select(periodos, value=24, label="Periodo").classes("w-full sm:w-40")
                ui.button("Actualizar", icon="refresh", on_click=lambda: dibujar_grafica.refresh()) \
                    .props("outline")
            with ui.row().classes("w-full gap-2"):
                ui.button("Exportar CSV", icon="download", on_click=lambda: exportar_csv()) \
                    .props("outline")
                ui.button("Exportar PDF", icon="picture_as_pdf", on_click=lambda: exportar_pdf()) \
                    .props("outline")
        esqueleto = ui.skeleton(type="rect").classes("w-full h-80")

        @ui.refreshable
        def dibujar_grafica() -> None:
            nonlocal esperando
            esperando = False
            actuales = {z["id"]: z for z in invernadero.instantanea(usuario)}
            seleccionada = actuales.get(selector_zona.value)
            if seleccionada is None:
                ui.label("La zona ya no está disponible. Elige otra o vuelve al panel.")
                return
            try:
                datos = invernadero.lecturas_periodo(usuario, selector_zona.value,
                                                     variable.value, periodo.value)
            except InvernaderoError as error:
                ui.label(str(error)).props('role="alert"')
                return
            esqueleto.set_visibility(False)
            lecturas = datos["filas"]
            rango = datos["rango"]
            ui.label(f"{seleccionada['cultivo']} · Rango ideal: {rango[0]:g}–{rango[1]:g} "
                     f"{unidades[variable.value]} (franja verde)").classes("texto-secundario text-sm")
            if variable.value == "luz":
                ui.label("Fuera del horario de iluminación, la oscuridad es esperada.") \
                    .classes("texto-secundario text-sm")
            if not lecturas:
                esperando = True
                with ui.card().classes("w-full estado-vacio gap-2"):
                    ui.label("Aún no hay lecturas en este periodo.")
                    ui.button("Volver al panel", on_click=lambda: ui.navigate.to("/"))
                return
            ui.echart(opciones_historial(lecturas, variables[variable.value],
                                         unidades[variable.value], rango,
                                         oscuro=bool(app.storage.user.get("oscuro", False)))) \
                .classes("w-full h-80") \
                .props('aria-label="Gráfica histórica con zoom y rango ideal"')
            ui.label(f"Última lectura: {lecturas[-1]['ts'].replace('T', ' ')}") \
                .classes("texto-secundario text-sm")

        def exportar_csv() -> None:
            try:
                datos = invernadero.lecturas_periodo(usuario, selector_zona.value,
                                                     variable.value, periodo.value, reducir=False)
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")
                return
            filas = [(f["ts"], f["valor"]) for f in datos["filas"]]
            ui.download(csv_exportar(("Fecha", f"{variables[variable.value]} ({unidades[variable.value]})"),
                                    filas),
                        filename=f"historico-{selector_zona.value}-{variable.value}.csv",
                        media_type="text/csv")

        def exportar_pdf() -> None:
            try:
                datos = invernadero.lecturas_periodo(usuario, selector_zona.value,
                                                     variable.value, periodo.value)
            except InvernaderoError as error:
                ui.notify(str(error), type="negative")
                return
            informe = pdf_historial(f"Histórico · {zonas[selector_zona.value]} · {variables[variable.value]}",
                                    f"Periodo: {periodos[periodo.value]}", datos["filas"], datos["rango"])
            ui.download(informe, filename=f"historico-{selector_zona.value}-{variable.value}.pdf",
                        media_type="application/pdf")

        for campo in (selector_zona, variable, periodo):
            campo.on_value_change(dibujar_grafica.refresh)
        ui.on("tema_cambiado", lambda _: dibujar_grafica.refresh())
        ui.timer(0.05, dibujar_grafica, once=True)
        ui.timer(2.0, lambda: dibujar_grafica.refresh() if esperando else None)


@ui.page("/alarmas", title="Alarmas · Invernadero")
def alarmas() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    with marco("Alarmas", usuario, "/alarmas"):
        ui.label("Revisa qué ocurre en el huerto y reconoce las alarmas que has visto.") \
            .classes("texto-secundario")
        with ui.card().classes("w-full gap-3"):
            with ui.row().classes("w-full items-end gap-3"):
                filtro_estado = ui.select({"Activa": "Pendientes", "Reconocida": "Reconocidas",
                                           "Resuelta": "Resueltas", "Todas": "Todas"},
                                          value="Activa", label="Estado").classes("w-full sm:w-48")
                filtro_severidad = ui.select({"Todas": "Todas", "AVISO": "Aviso",
                                              "CRITICA": "Crítica"}, value="Todas",
                                             label="Severidad").classes("w-full sm:w-48")
                actualizar = ui.button("Actualizar", icon="refresh").props("outline")
            with ui.row().classes("w-full items-center gap-3"):
                ui.button("Activar avisos del navegador", icon="notifications_active") \
                    .on("click", js_handler="() => window.invernaderoActivarAvisos()") \
                    .props("outline")
                silencio = ui.switch("Silenciar alarmas críticas",
                                     value=app.storage.user.get("silenciar_criticas", False))
                silencio.on_value_change(
                    lambda: app.storage.user.__setitem__("silenciar_criticas", bool(silencio.value)))
            ui.label("El sonido y la vibración requieren que el navegador permita avisos. "
                     "Silenciar conserva los indicadores visuales.").classes("texto-secundario text-sm")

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
            filas = invernadero.alarmas(usuario, limite=-1)
            consulta_anterior = filas
            if filtro_estado.value != "Todas":
                filas = [fila for fila in filas if fila["estado"] == filtro_estado.value]
            if filtro_severidad.value != "Todas":
                filas = [fila for fila in filas if fila["severidad"] == filtro_severidad.value]

            if not filas:
                with ui.card().classes("w-full estado-vacio gap-2"):
                    ui.icon("verified", size="lg")
                    ui.label("No hay alarmas con estos filtros.")
                    ui.button("Ver todas", on_click=lambda: (filtro_estado.set_value("Todas"),
                                                              filtro_severidad.set_value("Todas"))) \
                        .props("outline")
                return

            estados = {
                "Activa": ("Pendiente de reconocer", "#a31e19"),
                "Reconocida": ("Reconocida", "#8a5100"),
                "Resuelta": ("Resuelta", "#176244"),
            }

            for fila in filas:
                etiqueta, color = estados[fila["estado"]]
                gravedad = fila.get("severidad", "AVISO")
                fecha = fila["ts"].replace("T", " · ", 1)
                with ui.card().classes("w-full gap-2 tarjeta-alarma") \
                        .style("border-left: 5px solid #b3261e" if gravedad == "CRITICA" else
                               "border-left: 5px solid #9a6200"):
                    with ui.row().classes("w-full items-center justify-between gap-2"):
                        ui.label(fila["descripcion"]).classes("text-lg font-bold")
                        ui.badge(etiqueta).style(f"background:{color};color:#fff")
                        ui.badge(gravedad).style("background:#a31e19;color:#fff" if gravedad == "CRITICA"
                                                 else "background:#8a5100;color:#fff")

                    ui.label(f"{fila['zona']} · {fecha} · {fila.get('tipo', 'UMBRAL')}") \
                        .classes("text-sm texto-secundario")

                    if fila["reconocida_por"] and fila["ts_reconocida"]:
                        fecha_reconocida = fila["ts_reconocida"].replace("T", " · ", 1)
                        ui.label(
                            f"Reconocida por {fila['reconocida_por']} · {fecha_reconocida}"
                        ).classes("text-sm")

                    if fila["estado"] == "Activa":
                        ui.button(
                            "Reconocer",
                            icon="done",
                            on_click=lambda id_alarma=fila["id"]: reconocer(id_alarma),
                        ).props("outline")
                    elif fila["estado"] == "Resuelta" and fila.get("ts_resuelta"):
                        ui.label("Resuelta el " + fila["ts_resuelta"].replace("T", " · ", 1)) \
                            .classes("text-sm texto-secundario")

        def revisar_alarmas() -> None:
            filas = invernadero.alarmas(usuario, limite=-1)
            if filas != consulta_anterior:
                mostrar_alarmas.refresh()

        filtro_estado.on_value_change(mostrar_alarmas.refresh)
        filtro_severidad.on_value_change(mostrar_alarmas.refresh)
        actualizar.on_click(mostrar_alarmas.refresh)
        mostrar_alarmas()
        ui.timer(1.0, revisar_alarmas)


@ui.page("/programacion", title="Programación · Invernadero")
def programacion() -> None:
    usuario = exigir_sesion()
    if usuario is None:
        return

    luz = invernadero.horario_iluminacion(usuario)
    riego = invernadero.programa_riego(usuario)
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
                h = invernadero.horario_iluminacion(usuario)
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
                r = invernadero.programa_riego(usuario)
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
