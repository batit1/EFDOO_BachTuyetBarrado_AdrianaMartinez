"""Punto de entrada: python app.py"""
import logging
import os

from fastapi import Response
from nicegui import app, ui

from configuracion import Configuracion
from core.excepciones import InvernaderoError
from registro import configurar_logging

configurar_logging()
configuracion = Configuracion.desde_entorno()
os.environ["SIM_VELOCIDAD"] = str(configuracion.sim_velocidad)
if configuracion.modo_demo:
    logging.getLogger(__name__).warning(
        "MODO_DEMO activo: incidentes de demostración y alarmas críticas a los 30 s")

from ui.avisos import SERVICE_WORKER_JS
from ui.contexto import invernadero
from ui.paginas import actividad, login, panel  # noqa: F401  (al importarlas se registran las rutas)


@app.get("/sw.js", include_in_schema=False)
def service_worker() -> Response:
    """Service worker mínimo: permite notificaciones del sistema también en el móvil."""
    return Response(SERVICE_WORKER_JS, media_type="application/javascript",
                    headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


def informar_error(error: Exception) -> None:
    """Registra el detalle técnico y muestra un mensaje apto para la persona usuaria."""
    logging.getLogger(__name__).error("Error en la aplicación", exc_info=(
        type(error), error, error.__traceback__))
    mensaje = str(error) if isinstance(error, InvernaderoError) else (
        "No se pudo completar la operación. Inténtalo de nuevo.")
    try:
        ui.notify(mensaje, type="negative", close_button=True)
    except RuntimeError:  # no hay cliente activo (p. ej., una tarea de fondo)
        pass


def mostrar_error_pagina(error: Exception) -> None:
    logging.getLogger(__name__).error("Error al abrir una página", exc_info=(
        type(error), error, error.__traceback__))
    with ui.column().classes("w-full min-h-screen items-center justify-center p-4 gap-4"):
        ui.label("No se pudo abrir esta página.").classes("text-xl font-bold")
        ui.label("Vuelve al panel o inténtalo de nuevo.")
        ui.button("Ir al panel", on_click=lambda: ui.navigate.to("/"))


app.on_exception(informar_error)
app.on_page_exception(mostrar_error_pagina)
invernadero.iniciar()
app.on_shutdown(invernadero.detener)

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="Invernadero", host="127.0.0.1", port=configuracion.puerto, reload=False,
           storage_secret=configuracion.storage_secret)