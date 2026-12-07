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


def configurar_tema():
    """Tema compartido también por el login; los textos conservan contraste de noche."""
    ui.colors(primary="#2e7d32")
    ui.add_head_html("""<style>
      .texto-secundario { color: #53625a; }
      .body--dark .texto-secundario { color: #c4d2c8; }
      .resumen-alerta { color: #b71c1c; }
      .resumen-correcto { color: #2e7d32; }
      .body--dark .resumen-alerta { color: #ff8a80; }
      .body--dark .resumen-correcto { color: #a5d6a7; }
      /* NiceGUI 4.1 sitúa los colores !important de Quasar en quasar_importants. */
      @layer overrides {
        .body--dark .q-expansion-item .q-item,
        .body--dark .q-expansion-item .q-item__section,
        .body--dark .q-expansion-item .q-item__label { color: #e8f5e9 !important; }
        .body--dark .q-btn--outline,
        .body--dark .q-field--focused .q-field__label { color: #a5d6a7 !important; }
      }
      .q-chip__icon { color: inherit; }
      .menu-actual { background: rgba(255,255,255,.2); box-shadow: inset 0 -3px white; }
      .boton-menu { min-width: 44px; min-height: 44px; }
      @media (max-width: 639px) {
        .menu-texto, .marca-texto, .usuario-texto { display: none; }
        .cabecera { padding: 8px; gap: 4px; }
        .cabecera .q-btn { padding: 8px; }
      }
    </style>""")
    return ui.dark_mode(app.storage.user.get("oscuro", False))


@contextmanager
def marco(titulo: str, usuario: Usuario, ruta_actual: str = "/"):
    oscuro = configurar_tema()

    def alternar_oscuro() -> None:
        oscuro.toggle()
        app.storage.user["oscuro"] = oscuro.value

    with ui.header().classes("cabecera items-center justify-between gap-1"):
        with ui.row().classes("items-center gap-1"):
            ui.label("🌱 Invernadero").classes("marca-texto text-xl font-bold mr-4")
            for texto, ruta, icono, permiso in ENLACES:
                if permiso is None or usuario.puede(permiso):
                    with ui.button(icon=icono, on_click=lambda r=ruta: ui.navigate.to(r)) \
                            .props(f'flat color=white aria-label="{texto}"') \
                            .classes("boton-menu") as boton:
                        ui.label(texto).classes("menu-texto ml-2")
                        ui.tooltip(texto)
                        if ruta == ruta_actual:
                            boton.classes("menu-actual").props('aria-current="page"')
                        if ruta == "/alarmas":
                            contador = ui.badge("0", color="red").props("floating")
                            contador.set_visibility(False)
        with ui.row().classes("items-center gap-1"):
            ui.label(f"{usuario.nombre} · {usuario.rol}").classes("usuario-texto")
            ui.button(icon="dark_mode", on_click=alternar_oscuro) \
                .props('flat round color=white aria-label="Cambiar modo claro u oscuro"') \
                .tooltip("Cambiar modo claro u oscuro")
            ui.button(icon="logout", on_click=cerrar_sesion) \
                .props('flat round color=white aria-label="Cerrar sesión"') \
                .tooltip(f"Cerrar sesión de {usuario.nombre} ({usuario.rol})")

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
