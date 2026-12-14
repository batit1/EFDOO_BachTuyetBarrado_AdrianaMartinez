"""Contenido de los avisos con aspecto de notificación de móvil.

Módulo sin dependencias de NiceGUI: decide título, texto, consejo, sonido y vibración de cada
aviso según su severidad. La interfaz solo pinta lo que aquí se construye, así que se puede
probar sin navegador. Las alarmas siguen naciendo en el dominio; esto es únicamente presentación.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class EstiloAviso:
    clase: str  # sufijo de la clase CSS de la tarjeta
    titulo: str
    icono: str
    rol: str  # rol ARIA: «alert» interrumpe al lector de pantalla; «status» no
    persistente: bool  # permanece hasta reconocerse
    segundos: int | None  # cierre automático de la tarjeta (None = no se cierra sola)
    vibracion: tuple  # milisegundos de vibración y pausa, alternados
    tono: tuple  # pares (frecuencia en Hz, milisegundos); frecuencia 0 = silencio


ESTILOS = {
    "AVISO": EstiloAviso("aviso", "Aviso", "⚠️", "status", False, 12,
                         (150, 80, 150), ((660, 140), (0, 70), (660, 140))),
    "CRITICA": EstiloAviso("critica", "Alarma crítica", "🚨", "alert", True, None,
                           (400, 150, 400, 150, 800), ((880, 230), (660, 230)) * 3),
}

_EQUIPOS = {"V": ("Ventilación", "averiada"), "R": ("Riego", "averiado"),
            "I": ("Iluminación", "averiada")}
_SENSORES = {"T": "temperatura", "H": "humedad", "L": "luz"}
_CONSEJOS = {
    ("temperatura", "alta"): "Comprueba la ventilación y abre las ventanas si puedes.",
    ("temperatura", "baja"): "Protege el cultivo del frío y revisa el aislamiento.",
    ("humedad", "alta"): "Ventila el invernadero para evitar hongos.",
    ("humedad", "baja"): "Revisa el riego; puedes regar a mano desde el detalle de la zona.",
    ("luz", "alta"): "Valora dar sombra a la zona.",
    ("luz", "baja"): "Comprueba las lámparas y su horario de iluminación.",
}
_UMBRAL = re.compile(r"^(Temperatura|Humedad|Luz) (alta|baja)$")
_ACTUADOR = re.compile(r"^Actuador ([A-Z])-\S+ averiado$")
_SENSOR = re.compile(r"^Sensor ([A-Z])-\S+ sin datos$")
_PREVISION = re.compile(r"^Previsión: ")
CONSEJO_GENERICO = "Abre Alarmas para revisar el motivo."


def describir(descripcion: str) -> tuple[str, str]:
    """Texto legible y consejo breve para la descripción técnica de una alarma."""
    umbral = _UMBRAL.match(descripcion)
    if umbral:
        return descripcion, _CONSEJOS[(umbral.group(1).lower(), umbral.group(2))]
    actuador = _ACTUADOR.match(descripcion)
    if actuador and actuador.group(1) in _EQUIPOS:
        nombre, adjetivo = _EQUIPOS[actuador.group(1)]
        return (f"{nombre} {adjetivo}",
                "Revisa el equipo: mientras esté averiado no actuará de forma automática.")
    sensor = _SENSOR.match(descripcion)
    if sensor and sensor.group(1) in _SENSORES:
        return (f"Sensor de {_SENSORES[sensor.group(1)]} sin datos",
                "Comprueba su conexión: sin él no se puede vigilar esa variable.")
    if _PREVISION.match(descripcion):
        return descripcion, "Todavía está en rango, pero la tendencia la sacará de él: actúa ahora."
    return descripcion, CONSEJO_GENERICO


def construir_aviso(alarma: dict, *, silencio: bool = False) -> dict:
    """Datos serializables (JSON) de un aviso a partir de una fila de alarma de la fachada."""
    gravedad = alarma.get("severidad") if alarma.get("severidad") in ESTILOS else "AVISO"
    estilo = ESTILOS[gravedad]
    cuerpo, consejo = describir(alarma["descripcion"])
    zona = alarma.get("zona") or ""
    return {
        "id": alarma["id"], "severidad": gravedad, "clase": estilo.clase, "rol": estilo.rol,
        "icono": estilo.icono, "titulo": f"{estilo.titulo} · {zona}" if zona else estilo.titulo,
        "cuerpo": cuerpo, "consejo": consejo, "hora": (alarma.get("ts") or "")[11:16],
        "persistente": estilo.persistente, "segundos": estilo.segundos,
        "vibracion": list(estilo.vibracion), "tono": [list(par) for par in estilo.tono],
        "silencio": bool(silencio),
    }


def aviso_de_prueba() -> dict:
    """Aviso crítico de ejemplo para comprobar sonido, vibración y notificación antes de empezar."""
    aviso = construir_aviso({"id": 0, "severidad": "CRITICA", "descripcion": "Prueba de aviso",
                             "zona": "Prueba"})
    aviso["cuerpo"] = "Así se verá y sonará una alarma crítica."
    aviso["consejo"] = "Si no oyes nada, pulsa en cualquier parte de la página y vuelve a probar."
    return aviso


# Service worker mínimo (se sirve en /sw.js): Android solo muestra notificaciones desde uno,
# y al tocar la notificación lleva a la bandeja de alarmas.
SERVICE_WORKER_JS = """self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (evento) { evento.waitUntil(self.clients.claim()); });
self.addEventListener('notificationclick', function (evento) {
  evento.notification.close();
  var destino = (evento.notification.data && evento.notification.data.url) || '/alarmas';
  evento.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(
    function (ventanas) {
      for (var i = 0; i < ventanas.length; i++) {
        if ('focus' in ventanas[i]) {
          if ('navigate' in ventanas[i]) ventanas[i].navigate(destino);
          return ventanas[i].focus();
        }
      }
      return self.clients.openWindow(destino);
    }));
});
"""