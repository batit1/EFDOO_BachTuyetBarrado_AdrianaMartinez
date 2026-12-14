"""Marco común de todas las páginas: cabecera, menú, usuario, modo oscuro y avisos de alarma."""
from contextlib import contextmanager
import json

from nicegui import app, ui

from core.excepciones import InvernaderoError
from ui.avisos import aviso_de_prueba, construir_aviso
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
      /* Avisos con aspecto de notificación de móvil: tarjeta emergente bajo la cabecera. */
      .avisos-pila { position: fixed; z-index: 5000; left: 0; right: 0;
        top: calc(env(safe-area-inset-top, 0px) + 64px); padding: 8px; box-sizing: border-box;
        display: flex; flex-direction: column; align-items: center; gap: 8px;
        pointer-events: none; }
      .aviso-movil { pointer-events: auto; width: 100%; max-width: 520px; box-sizing: border-box;
        border-radius: 18px; padding: 12px 14px; color: #fff; display: flex;
        flex-direction: column; gap: 10px; box-shadow: 0 12px 32px rgba(0,0,0,.4);
        animation: aviso-entrada .35s ease-out; }
      .aviso-aviso { background: #8a5100; border: 2px solid #ffcc80; }
      .aviso-critica { background: #a31e19; border: 2px solid #ff8a80;
        animation: aviso-entrada .35s ease-out, aviso-pulso 1.4s ease-in-out .4s infinite; }
      .aviso-boton { min-height: 48px; font-weight: 700; }
      .boton-demo { position: fixed; z-index: 4000; right: 16px;
        bottom: calc(env(safe-area-inset-bottom, 0px) + 16px); }
      @keyframes aviso-entrada { from { transform: translateY(-130%); opacity: 0; }
                                 to { transform: none; opacity: 1; } }
      @keyframes aviso-pulso {
        0%, 100% { box-shadow: 0 12px 32px rgba(0,0,0,.4), 0 0 0 0 rgba(255,82,82,.75); }
        50% { box-shadow: 0 12px 32px rgba(0,0,0,.4), 0 0 0 14px rgba(255,82,82,0); } }
      @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after { animation-duration: .01ms !important;
          transition-duration: .01ms !important; scroll-behavior: auto !important; }
        .aviso-movil { animation: none !important; }
      }
      @media (max-width: 639px) {
        .menu-texto, .marca-texto, .usuario-texto { display: none; }
        .cabecera { padding: 6px 4px; gap: 0; }
        .cabecera .q-btn { padding: 6px; min-width: 44px; }
        .contenido-principal { padding: 12px; }
      }
    </style>""")
    ui.add_head_html("""<script>
      (function () {
        var W = window;
        // Los navegadores solo dejan sonar el audio tras un gesto: el primer toque lo desbloquea.
        W.invernaderoDesbloquearAudio = function () {
          try {
            var Contexto = W.AudioContext || W.webkitAudioContext;
            if (!Contexto) return;
            W.invernaderoAudio = W.invernaderoAudio || new Contexto();
            if (W.invernaderoAudio.state === 'suspended') W.invernaderoAudio.resume();
          } catch (_) { /* los avisos visuales siguen disponibles */ }
        };
        ['pointerdown', 'keydown', 'touchstart'].forEach(function (tipo) {
          W.addEventListener(tipo, W.invernaderoDesbloquearAudio, { once: true, passive: true });
        });
        W.invernaderoActivarAvisos = async function () {
          W.invernaderoDesbloquearAudio();
          if ('Notification' in W && Notification.permission === 'default') {
            try { await Notification.requestPermission(); } catch (_) { /* sin permiso */ }
          }
        };
        // tono: lista de [frecuencia en Hz, milisegundos]; frecuencia 0 = silencio.
        W.invernaderoSonar = function (tono, volumen) {
          try {
            W.invernaderoDesbloquearAudio();
            var ctx = W.invernaderoAudio;
            if (!ctx) return;
            var t = ctx.currentTime + 0.02;
            tono.forEach(function (par) {
              var duracion = par[1] / 1000;
              if (par[0] > 0) {
                var oscilador = ctx.createOscillator(), ganancia = ctx.createGain();
                oscilador.type = 'square'; oscilador.frequency.value = par[0];
                ganancia.gain.setValueAtTime(0.0001, t);
                ganancia.gain.exponentialRampToValueAtTime(volumen, t + 0.02);
                ganancia.gain.exponentialRampToValueAtTime(0.0001, t + duracion);
                oscilador.connect(ganancia); ganancia.connect(ctx.destination);
                oscilador.start(t); oscilador.stop(t + duracion + 0.02);
              }
              t += duracion;
            });
          } catch (_) { /* audio bloqueado por el navegador */ }
        };
        // Notificación del sistema: en móvil debe salir del service worker; en escritorio vale
        // también el constructor clásico. Los avisos leves solo salen si la pestaña no se ve.
        W.invernaderoNotificar = async function (a) {
          if (!('Notification' in W) || Notification.permission !== 'granted') return;
          if (a.severidad !== 'CRITICA' && !document.hidden) return;
          var opciones = { body: a.cuerpo + ' · ' + a.consejo, tag: 'invernadero-' + a.id,
            renotify: true, requireInteraction: !!a.persistente, data: { url: '/alarmas' },
            actions: [{ action: 'ver', title: 'Ver alarmas' }] };
          if (a.silencio) { opciones.silent = true; } else { opciones.vibrate = a.vibracion; }
          try {
            var registro = navigator.serviceWorker && await navigator.serviceWorker.getRegistration();
            if (registro) { await registro.showNotification(a.titulo, opciones); return; }
          } catch (_) { /* se prueba el constructor clásico */ }
          try { delete opciones.actions; new Notification(a.titulo, opciones); }
          catch (_) { /* este navegador no permite notificaciones del sistema */ }
        };
        // Si la pestaña está oculta, el título parpadea hasta que se vuelve a ella.
        W.invernaderoParpadeo = function (texto) {
          if (!document.hidden) return;
          var original = W.invernaderoTituloOriginal || (W.invernaderoTituloOriginal = document.title);
          clearInterval(W.invernaderoParpadeoId);
          var alterno = false;
          W.invernaderoParpadeoId = setInterval(function () {
            alterno = !alterno; document.title = alterno ? texto : original;
          }, 900);
          var parar = function () {
            if (document.hidden) return;
            clearInterval(W.invernaderoParpadeoId); document.title = original;
            document.removeEventListener('visibilitychange', parar);
          };
          document.addEventListener('visibilitychange', parar);
        };
        W.invernaderoSenal = function (a) {
          if (!a.silencio) {
            W.invernaderoSonar(a.tono, a.severidad === 'CRITICA' ? 0.16 : 0.08);
            try { if (navigator.vibrate) navigator.vibrate(a.vibracion); } catch (_) { /* sin vibración */ }
          }
          W.invernaderoNotificar(a);
          W.invernaderoParpadeo((a.severidad === 'CRITICA' ? '🚨 ' : '⚠️ ') + a.titulo);
        };
        W.invernaderoProbarAvisos = async function (a) {
          await W.invernaderoActivarAvisos();
          W.invernaderoSenal(a);
        };
        if ('serviceWorker' in navigator) {
          W.addEventListener('load', function () {
            navigator.serviceWorker.register('/sw.js').catch(function () { /* sin service worker */ });
          });
        }
      })();
    </script>""")
    return ui.dark_mode(app.storage.user.get("oscuro", False))


def _boton_demo(usuario) -> None:
    """Botón flotante del modo demostración; solo se crea con MODO_DEMO=1."""

    def abrir() -> None:
        zonas = {z["id"]: f"{z['emoji']} {z['nombre']}" for z in invernadero.instantanea(usuario)}
        with ui.dialog() as dialogo, ui.card().classes("w-full max-w-md gap-3"):
            ui.label("🎬 Modo demostración").classes("text-xl font-bold")
            ui.label("Provoca un incidente en tu huerto para enseñar cómo reacciona el sistema: "
                     "el aviso salta en segundos y se vuelve crítico si no lo reconoces.") \
                .classes("texto-secundario text-sm")
            ui.button("Activar y probar avisos", icon="notifications_active") \
                .on("click", js_handler=f"() => window.invernaderoProbarAvisos({json.dumps(aviso_de_prueba())})") \
                .props("outline").classes("w-full")
            if not zonas:
                ui.label("Añade primero una zona para poder provocar incidentes.") \
                    .classes("font-semibold")
            else:
                zona = ui.select(zonas, value=next(iter(zonas)), label="Zona").classes("w-full")

                def lanzar(tipo: str) -> None:
                    try:
                        texto = invernadero.provocar_incidente(usuario, zona.value, tipo)
                    except InvernaderoError as error:
                        ui.notify(str(error), type="negative")
                        return
                    dialogo.close()
                    ui.notify(texto, type="warning", position="bottom", timeout=7000, multi_line=True)

                def restablecer() -> None:
                    cantidad = invernadero.restablecer_incidentes(usuario)
                    dialogo.close()
                    ui.notify(f"Incidentes restablecidos en {cantidad} zona(s)" if cantidad
                              else "No había incidentes de demostración", type="positive",
                              position="bottom")

                ui.button("🔥 Ola de calor", on_click=lambda: lanzar("calor")).classes("w-full")
                ui.button("🔧 Avería de la ventilación", on_click=lambda: lanzar("averia")) \
                    .classes("w-full")
                ui.button("🚨 Calor con ventilación averiada", on_click=lambda: lanzar("completo")) \
                    .props("color=negative").classes("w-full")
                ui.button("✅ Restablecer", on_click=restablecer).props("outline").classes("w-full")
            ui.button("Cerrar", on_click=dialogo.close).props("flat")
        dialogo.open()

    ui.button(icon="science", on_click=abrir) \
        .props('round size=lg color=deep-orange aria-label="Modo demostración"') \
        .classes("boton-demo").tooltip("Modo demostración")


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

    # --- Avisos de alarma: tarjeta emergente con «Reconocer», sonido, vibración y notificación ---
    pila = ui.element("div").classes("avisos-pila")
    tarjetas = {}  # id de alarma -> {"tarjeta": elemento, "severidad": str}
    descartadas = set()  # (id, severidad) que la persona cerró con la X en esta página

    def pendientes() -> list:
        return [a for a in invernadero.alarmas(usuario, solo_abiertas=True)
                if a["estado"] == "Activa"]

    conocidas = {a["id"] for a in pendientes()}
    clave_criticas = f"criticas_vistas_{usuario.nombre}"
    criticas_vistas = set(app.storage.user.get(clave_criticas, []))

    def cerrar_tarjeta(id_alarma: int, descartar_gravedad: str | None = None) -> None:
        datos = tarjetas.pop(id_alarma, None)
        if datos is not None:
            datos["tarjeta"].delete()
        if descartar_gravedad:
            descartadas.add((id_alarma, descartar_gravedad))

    def reconocer(id_alarma: int) -> None:
        try:
            invernadero.reconocer_alarma(id_alarma, usuario)
        except InvernaderoError as error:
            ui.notify(str(error), type="negative")
        else:
            ui.notify("Alarma reconocida", type="positive")
        cerrar_tarjeta(id_alarma)

    def mostrar_tarjeta(aviso: dict) -> None:
        id_alarma, gravedad = aviso["id"], aviso["severidad"]
        with pila:
            with ui.element("div").classes(f"aviso-movil aviso-{aviso['clase']}") \
                    .props(f'role="{aviso["rol"]}"') as tarjeta:
                with ui.row().classes("w-full items-start no-wrap gap-2"):
                    ui.label(aviso["icono"]).classes("text-3xl")
                    with ui.column().classes("grow gap-0").style("min-width: 0"):
                        ui.label(aviso["titulo"]).classes("text-sm font-bold")
                        ui.label(aviso["cuerpo"]).classes("text-xl font-bold")
                        ui.label(aviso["consejo"]).classes("text-sm")
                        if aviso["hora"]:
                            ui.label(f"Desde las {aviso['hora']}").classes("text-xs") \
                                .style("opacity: .85")
                    ui.button(icon="close", on_click=lambda: cerrar_tarjeta(id_alarma, gravedad)) \
                        .props('flat round dense color=white aria-label="Cerrar aviso"')
                with ui.row().classes("w-full no-wrap gap-2"):
                    ui.button("Reconocer", icon="done", on_click=lambda: reconocer(id_alarma)) \
                        .props("unelevated color=white text-color=black").classes("grow aviso-boton")
                    ui.button("Ver", icon="open_in_new", on_click=lambda: ui.navigate.to("/alarmas")) \
                        .props("flat color=white").classes("aviso-boton")
        tarjetas[id_alarma] = {"tarjeta": tarjeta, "severidad": gravedad}
        if aviso["segundos"]:
            ui.timer(aviso["segundos"], lambda: cerrar_tarjeta(id_alarma, gravedad), once=True)

    def revisar_alarmas() -> None:
        actuales = pendientes()
        contador.set_text(str(len(actuales)))
        contador.set_visibility(bool(actuales))
        vigentes = {a["id"] for a in actuales}
        for id_alarma in [i for i in tarjetas if i not in vigentes]:
            cerrar_tarjeta(id_alarma)  # reconocida en otro sitio o resuelta
        silencio = bool(app.storage.user.get("silenciar_criticas", False))
        for alarma in actuales:
            id_alarma, gravedad = alarma["id"], alarma["severidad"]
            nueva = id_alarma not in conocidas
            conocidas.add(id_alarma)
            visible = tarjetas.get(id_alarma)
            if visible is not None and visible["severidad"] != gravedad:
                cerrar_tarjeta(id_alarma)  # escalada de AVISO a CRITICA: se sustituye la tarjeta
                visible = None
            critica_nueva = gravedad == "CRITICA" and id_alarma not in criticas_vistas
            aviso = construir_aviso(alarma, silencio=silencio)
            if (visible is None and (nueva or gravedad == "CRITICA")
                    and (id_alarma, gravedad) not in descartadas):
                mostrar_tarjeta(aviso)  # las críticas se repiten en cada página hasta reconocerlas
            if nueva or critica_nueva:
                ui.run_javascript(f"window.invernaderoSenal({json.dumps(aviso)})")
            if critica_nueva:
                criticas_vistas.add(id_alarma)
                app.storage.user[clave_criticas] = list(criticas_vistas)[-100:]

    if getattr(invernadero, "MODO_DEMO", False):
        _boton_demo(usuario)
    ui.timer(0.2, revisar_alarmas, once=True)
    ui.timer(1.0, revisar_alarmas)