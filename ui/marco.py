"""Marco común de todas las páginas: cabecera, menú, usuario y modo oscuro."""
from contextlib import contextmanager
import json

from nicegui import app, ui

from ui.contexto import invernadero
from ui.sesion import cerrar_sesion

# (texto, ruta, icono)
ENLACES = [
    ("Panel", "/", "dashboard"),
    ("Alarmas", "/alarmas", "notifications"),
    ("Histórico", "/historial", "show_chart"),
    ("Actividad", "/actividad", "history"),
    ("Programación", "/programacion", "schedule"),
]


def configurar_tema():
    """Tema compartido también por el login; los textos conservan contraste de noche."""
    ui.colors(primary="#176244")
    ui.add_head_html("""<style>
      body { font-family: Inter, Roboto, Arial, sans-serif; background: #f5f8f5; color: #172820; }
      .body--dark { background: #101c19; color: #edf5ef; }
      .texto-secundario { color: #4a5b52; }
      .body--dark .texto-secundario { color: #c4d7cb; }
      .resumen-alerta { color: #b71c1c; }
      .resumen-correcto { color: #176244; }
      .body--dark .resumen-alerta { color: #ff8a80; }
      .body--dark .resumen-correcto { color: #a5d6a7; }
      .q-card { border-radius: 16px; box-shadow: 0 5px 22px rgba(13, 51, 35, .08); }
      .body--dark .q-card { box-shadow: 0 5px 22px rgba(0,0,0,.22); }
      .tarjeta-metrica { min-width: 0; flex: 1 1 180px; }
      .tarjeta-zona { min-width: 0; border-left: 4px solid #176244; }
      .tarjeta-zona.alerta { border-left-color: #b3261e; }
      .mini-grafica { width: 100%; height: 72px; }
      .estado-vacio { align-items: flex-start; padding: 24px; }
      .tarjeta-actividad { overflow-wrap: anywhere; }
      .q-btn, .q-field { border-radius: 10px; }
      :focus-visible { outline: 3px solid #1464a0 !important; outline-offset: 3px; }
      .body--dark :focus-visible { outline-color: #80c4ff !important; }
      /* NiceGUI 4.1 sitúa los colores !important de Quasar en quasar_importants. */
      @layer overrides {
        .body--dark .q-expansion-item .q-item,
        .body--dark .q-expansion-item .q-item__section,
        .body--dark .q-expansion-item .q-item__label { color: #e8f5e9 !important; }
        .body--dark .q-btn--outline,
        .body--dark .q-field--focused .q-field__label { color: #bde8c5 !important; }
      }
      .q-chip__icon { color: inherit; }
      .menu-actual { background: rgba(255,255,255,.2); box-shadow: inset 0 -3px white; }
      .boton-menu { min-width: 44px; min-height: 44px; }
      @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after { animation-duration: .01ms !important;
          transition-duration: .01ms !important; scroll-behavior: auto !important; }
      }
      @media (max-width: 639px) {
        .menu-texto, .marca-texto, .usuario-texto { display: none; }
        .cabecera { padding: 6px 4px; gap: 0; }
        .cabecera .q-btn { padding: 6px; min-width: 44px; }
        .contenido-principal { padding: 12px; }
      }
    </style>""")
    ui.add_head_html("""<script>
      window.invernaderoActivarAvisos = async function () {
        if ('Notification' in window && Notification.permission === 'default')
          await Notification.requestPermission();
        try {
          window.invernaderoAudio = window.invernaderoAudio ||
            new (window.AudioContext || window.webkitAudioContext)();
          await window.invernaderoAudio.resume();
        } catch (_) { /* los avisos visuales siguen disponibles */ }
      };
      window.invernaderoAvisoCritico = function (titulo, cuerpo) {
        try {
          const ctx = window.invernaderoAudio || new (window.AudioContext || window.webkitAudioContext)();
          const tono = ctx.createOscillator(), ganancia = ctx.createGain();
          tono.type = 'sine'; tono.frequency.value = 740;
          ganancia.gain.setValueAtTime(0.001, ctx.currentTime);
          ganancia.gain.exponentialRampToValueAtTime(0.08, ctx.currentTime + 0.03);
          ganancia.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.28);
          tono.connect(ganancia); ganancia.connect(ctx.destination);
          tono.start(); tono.stop(ctx.currentTime + 0.3);
        } catch (_) { /* audio bloqueado por el navegador */ }
        if (navigator.vibrate) navigator.vibrate([160, 80, 160]);
        if ('Notification' in window && Notification.permission === 'granted')
          new Notification(titulo, { body: cuerpo, tag: 'invernadero-critica' });
      };
    </script>""")
    return ui.dark_mode(app.storage.user.get("oscuro", False))


@contextmanager
def marco(titulo: str, usuario, ruta_actual: str = "/"):
    oscuro = configurar_tema()

    def alternar_oscuro() -> None:
        oscuro.toggle()
        app.storage.user["oscuro"] = oscuro.value
        ui.run_javascript("emitEvent('tema_cambiado', {})")

    with ui.header().classes("cabecera items-center justify-between gap-1"):
        with ui.row().classes("items-center gap-0 sm:gap-1"):
            ui.label("🌱 Invernadero").classes("marca-texto text-xl font-bold mr-4")
            for texto, ruta, icono in ENLACES:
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
        with ui.row().classes("items-center gap-0 sm:gap-1"):
            ui.label(usuario.nombre).classes("usuario-texto")
            ui.button(icon="dark_mode", on_click=alternar_oscuro) \
                .props('flat round color=white aria-label="Cambiar modo claro u oscuro"') \
                .tooltip("Cambiar modo claro u oscuro")
            ui.button(icon="logout", on_click=cerrar_sesion) \
                .props('flat round color=white aria-label="Cerrar sesión"') \
                .tooltip(f"Cerrar sesión de {usuario.nombre}")

    with ui.column().classes("contenido-principal w-full max-w-6xl mx-auto p-4 gap-4"):
        ui.label(titulo).classes("text-2xl sm:text-3xl font-bold")
        yield

    # Contador de alarmas pendientes y aviso emergente cuando salta una nueva
    pendientes = lambda: [a for a in invernadero.alarmas(usuario, solo_abiertas=True)
                          if a["estado"] == "Activa"]
    conocidas = {a["id"] for a in pendientes()}
    clave_criticas = f"criticas_vistas_{usuario.nombre}"
    criticas_vistas = set(app.storage.user.get(clave_criticas, []))

    def revisar_alarmas() -> None:
        actuales = pendientes()
        contador.set_text(str(len(actuales)))
        contador.set_visibility(bool(actuales))
        for alarma in actuales:
            if alarma["id"] not in conocidas:
                conocidas.add(alarma["id"])
                ui.notify(f"🔔 {alarma['descripcion']} en {alarma['zona']}", type="negative",
                          position="top-right", close_button=True, timeout=8000)
            if alarma["severidad"] == "CRITICA" and alarma["id"] not in criticas_vistas:
                criticas_vistas.add(alarma["id"])
                app.storage.user[clave_criticas] = list(criticas_vistas)[-100:]
                if not app.storage.user.get("silenciar_criticas", False):
                    ui.run_javascript("window.invernaderoAvisoCritico(" +
                        json.dumps("Alarma crítica · Invernadero") + "," +
                        json.dumps(f"{alarma['descripcion']} en {alarma['zona']}") + ")")

    revisar_alarmas()
    ui.timer(2.0, revisar_alarmas)
