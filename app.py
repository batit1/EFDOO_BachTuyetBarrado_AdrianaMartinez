"""Punto de entrada: python app.py"""
from nicegui import app, ui

from ui.contexto import invernadero
from ui.paginas import login, panel  # noqa: F401  (al importarlas se registran las rutas)

invernadero.iniciar()
app.on_shutdown(invernadero.detener)

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="Invernadero", port=8080, reload=False,
           storage_secret="invernadero-doo-clave-de-sesion")
