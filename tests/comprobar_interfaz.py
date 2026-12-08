"""Prueba opcional en navegador real: python -m tests.comprobar_interfaz.

Requiere Playwright (pip install playwright) y Edge, o --navegador RUTA.
Usa SQLite en memoria y sesiones temporales; no toca los datos de la aplicación.
Guarda capturas y el registro en docs/capturas/.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def servidor(puerto):
    from unittest.mock import patch
    from db.repositorio import Repositorio
    Repositorio.instancia(":memory:")
    import app as aplicacion
    consultar = aplicacion.invernadero.lecturas_periodo
    primera = True

    def lecturas_al_arrancar(*args, **kwargs):
        # Reproduce de forma determinista la espera inicial, sin depender de la velocidad del sensor.
        nonlocal primera
        if primera:
            primera = False
            datos = consultar(*args, **kwargs)
            return {**datos, "filas": []}
        return consultar(*args, **kwargs)

    with patch.object(aplicacion.invernadero, "lecturas_periodo", side_effect=lecturas_al_arrancar):
        aplicacion.ui.run(host="127.0.0.1", port=puerto, reload=False, show=False,
                          storage_secret="sesion-temporal-prueba-ux")


def comprobar(url, salida, navegador):
    from playwright.sync_api import sync_playwright, expect

    expect.set_options(timeout=20000)
    errores = []
    with sync_playwright() as p:
        opciones = {"executable_path": navegador} if navegador else {"channel": "msedge"}
        browser = p.chromium.launch(headless=True, **opciones)
        contexto = browser.new_context(viewport={"width": 1280, "height": 900})
        pagina = contexto.new_page()
        pagina.on("pageerror", lambda e: errores.append(str(e)))
        pagina.on("pageerror", lambda e: print("Error JavaScript:", e, flush=True))
        pagina.set_default_timeout(12000)
        pagina.set_default_navigation_timeout(45000)
        def capturar(nombre):
            pagina.wait_for_load_state("domcontentloaded")
            pagina.evaluate("window.scrollTo(0, 0)")
            pagina.wait_for_timeout(150)
            pagina.screenshot(path=str(salida / nombre), full_page=True)
        pagina.set_viewport_size({"width": 360, "height": 800})
        pagina.goto(url + "/login")
        expect(pagina.get_by_role("tab", name="Iniciar sesión", exact=True)).to_be_visible()
        pagina.get_by_role("button", name="Iniciar sesión", exact=True).click()
        expect(pagina.get_by_text("Introduce tu usuario.", exact=True)).to_be_visible()
        expect(pagina.get_by_text("Introduce tu contraseña.", exact=True)).to_be_visible()
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        capturar("login-360.png")

        def crear_cuenta(nombre, completar_tour=False):
            pagina.get_by_role("tab", name="Crear cuenta", exact=True).click()
            pagina.get_by_label("Usuario", exact=True).fill(nombre)
            pagina.get_by_label("Contraseña", exact=True).fill("secreto1")
            pagina.get_by_label("Repite la contraseña", exact=True).fill("secreto1")
            pagina.get_by_label("Repite la contraseña", exact=True).press("Enter")
            expect(pagina.get_by_text("Zonas: 0 de 6", exact=True)).to_be_visible()
            if completar_tour:
                for paso in range(1, 4):
                    expect(pagina.get_by_text(f"Paso {paso} de 4", exact=True)).to_be_visible()
                    pagina.get_by_role("button", name="Siguiente", exact=True).click()
                expect(pagina.get_by_text("Paso 4 de 4", exact=True)).to_be_visible()
                pagina.get_by_role("button", name="Terminar", exact=True).click()
            else:
                pagina.get_by_role("button", name="Saltar tour", exact=True).click()
            expect(pagina.get_by_role("button", name="Añade tu primera zona", exact=True)).to_be_visible()

        pagina.get_by_role("tab", name="Crear cuenta", exact=True).click()
        campo = pagina.get_by_label("Usuario", exact=True)
        expect(campo).to_be_focused()
        campo.fill("ab")
        expect(pagina.get_by_text("Usa de 3 a 20 letras", exact=False)).to_be_visible()
        campo.fill("ana_ux")
        clave = pagina.get_by_label("Contraseña", exact=True)
        clave.fill("123")
        expect(pagina.get_by_text("Usa al menos 6 caracteres.", exact=True)).to_be_visible()
        clave.fill("secreto1")
        # El control nativo de NiceGUI permite revelar y volver a ocultar la clave.
        clave.locator("xpath=ancestor::label").locator(".q-icon").filter(has_text=re.compile("visibility")).click()
        expect(clave).to_have_attribute("type", "text")
        clave.locator("xpath=ancestor::label").locator(".q-icon").filter(has_text=re.compile("visibility")).click()
        expect(clave).to_have_attribute("type", "password")
        pagina.get_by_label("Repite la contraseña", exact=True).fill("distinta")
        expect(pagina.get_by_text("Las contraseñas deben coincidir.", exact=True)).to_be_visible()
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        capturar("registro-360.png")
        crear_cuenta("ana_ux", completar_tour=True)
        capturar("huerto-vacio-360.png")
        pagina.get_by_role("button", name="Añade tu primera zona", exact=True).click()
        pagina.get_by_label("Nombre de la zona", exact=True).fill("Tomates")
        pagina.get_by_role("dialog").get_by_role("button", name="Añadir zona", exact=True).click()
        expect(pagina.get_by_text("Zonas: 1 de 6", exact=True)).to_be_visible()
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        expect(pagina.get_by_text("Salud 24 h:", exact=False)).to_be_visible()
        assert pagina.evaluate("document.querySelector('.tarjeta-zona').getBoundingClientRect().top > document.querySelector('.plano-visor').getBoundingClientRect().top")
        capturar("panel-360.png")
        pagina.set_viewport_size({"width": 1280, "height": 900})
        expect(pagina.get_by_role("button", name="Panel", exact=True)).to_have_attribute("aria-current", "page")
        expect(pagina).to_have_title("Panel · Invernadero")
        capturar("panel.png")

        # Los nodos, el foco y las animaciones deben sobrevivir a varias actualizaciones.
        zona = pagina.locator('[data-zona="z1"]')
        zona.focus()
        pagina.evaluate("window.zonaOriginal = document.querySelector('[data-zona=\"z1\"]')")
        pagina.wait_for_timeout(2300)
        assert pagina.evaluate("window.zonaOriginal === document.querySelector('[data-zona=\"z1\"]')")
        expect(zona).to_be_focused()
        zona.press("Enter")
        expect(pagina.get_by_role("button", name="Ver histórico", exact=True)).to_be_visible()
        expect(pagina.get_by_text("En rango", exact=True).first).to_be_visible()
        pagina.get_by_role("button", name="Ver histórico", exact=True).click()
        expect(pagina).to_have_url(url + "/historial?zona=z1")
        expect(pagina.get_by_text("Tomate · Rango ideal:", exact=False)).to_be_visible()
        expect(pagina.get_by_text("Aún no hay lecturas en este periodo.", exact=False)).to_be_visible()
        expect(pagina.get_by_text("Última lectura:", exact=False)).to_be_visible()
        pagina.get_by_role("button", name="Actualizar", exact=True).click()
        with pagina.expect_download() as descarga_csv:
            pagina.get_by_role("button", name="Exportar CSV", exact=True).click()
        assert descarga_csv.value.suggested_filename.endswith(".csv")
        with pagina.expect_download() as descarga_pdf:
            pagina.get_by_role("button", name="Exportar PDF", exact=True).click()
        assert descarga_pdf.value.suggested_filename.endswith(".pdf")
        capturar("historial.png")
        pagina.goto(url + "/historial?zona=no-existe")
        expect(pagina.get_by_text("La zona del enlace no está disponible", exact=False)).to_be_visible()

        pagina.get_by_role("button", name="Programación", exact=True).click()
        expect(pagina.get_by_role("button", name="Guardar horario", exact=True)).to_be_disabled()
        pagina.get_by_label("Hora de inicio", exact=True).fill("08:15")
        expect(pagina.get_by_text("Tienes cambios sin guardar.", exact=True)).to_be_visible()
        avisos_salida = []
        def conservar_cambios(dialogo):
            avisos_salida.append(dialogo.type)
            dialogo.dismiss()
        pagina.once("dialog", conservar_cambios)
        pagina.get_by_role("button", name="Panel", exact=True).click(no_wait_after=True)
        pagina.wait_for_timeout(500)
        assert avisos_salida == ["beforeunload"]
        expect(pagina).to_have_url(url + "/programacion")
        pagina.get_by_role("button", name="Guardar horario", exact=True).click()
        expect(pagina.get_by_text("Tienes cambios sin guardar.", exact=True)).not_to_be_visible()
        pagina.get_by_label("Añadir hora de riego", exact=True).fill("12:34")
        expect(pagina.get_by_role("button", name="Guardar programa de riego", exact=True)).to_be_disabled()
        pagina.get_by_role("button", name="Añadir hora", exact=True).click()
        expect(pagina.get_by_role("button", name="Quitar riego de las 12:34", exact=True)).to_be_visible()
        pagina.get_by_role("button", name="Guardar programa de riego", exact=True).click()
        expect(pagina.get_by_text("Tienes cambios sin guardar.", exact=True)).not_to_be_visible()
        pagina.get_by_role("button", name="Quitar riego de las 12:34", exact=True).click()
        expect(pagina.get_by_text("Tienes cambios sin guardar.", exact=True)).to_be_visible()
        pagina.get_by_role("button", name="Guardar programa de riego", exact=True).click()
        capturar("programacion.png")

        pagina.get_by_role("button", name="Alarmas", exact=True).click()
        expect(pagina.get_by_role("button", name="Simular prueba", exact=True)).to_have_count(0)
        expect(pagina.get_by_text("Herramientas de simulación", exact=True)).to_have_count(0)
        expect(pagina.get_by_label("Severidad", exact=True)).to_be_visible()
        capturar("alarmas.png")
        pagina.get_by_role("button", name="Actividad", exact=True).click()
        expect(pagina.get_by_text("Actividad del huerto", exact=True)).to_be_visible()
        expect(pagina.get_by_label("Acción", exact=True)).to_be_visible()
        capturar("actividad.png")
        pagina.get_by_role("button", name="Panel", exact=True).click()
        zona.focus()
        zona.press("Enter")
        pagina.get_by_role("button", name="Controlar Riego", exact=True).click()
        pagina.get_by_label("Modo", exact=True).click()
        pagina.get_by_text("Manual", exact=True).last.click()
        pagina.get_by_text("Encendido", exact=True).click()
        pagina.get_by_role("button", name="Guardar control", exact=True).click()
        pagina.wait_for_function("document.querySelector('[data-zona=\"z1\"] .gota')")
        pagina.evaluate("""() => {
          window.gota = document.querySelector('[data-zona="z1"] .gota');
          window.caida = gota.getAnimations()[0];
          window.tiempoCaida = caida.currentTime;
        }""")
        pagina.wait_for_timeout(2100)
        assert pagina.evaluate("""() => gota === document.querySelector('[data-zona="z1"] .gota') &&
          caida === gota.getAnimations()[0] && caida.currentTime > tiempoCaida + 1500""")
        pagina.get_by_role("button", name="Cerrar", exact=True).click()

        # Completa el cupo con zonas creadas por la propia persona.
        for indice in range(4):
            pagina.get_by_role("main").get_by_role("button", name="Añadir zona", exact=True).click()
            pagina.get_by_label("Nombre de la zona", exact=True).fill(f"Zona {indice + 2}")
            pagina.get_by_role("dialog").get_by_role("button", name="Añadir zona", exact=True).click()
            expect(pagina.get_by_text(f"Zonas: {indice + 2} de 6", exact=True)).to_be_visible()

        # Sexta zona con metacaracteres: SVG válido, límite visible y recuperación al eliminar.
        pagina.get_by_role("main").get_by_role("button", name="Añadir zona", exact=True).click()
        pagina.get_by_label("Nombre de la zona", exact=True).fill('A & B <huerto> "sur"')
        pagina.get_by_role("dialog").get_by_role("button", name="Añadir zona", exact=True).click()
        expect(pagina.get_by_text("Zonas: 6 de 6", exact=True)).to_be_visible()
        expect(pagina.get_by_role("main").get_by_role("button", name="Añadir zona", exact=True)).to_be_disabled()
        nueva = pagina.get_by_role("button", name='Ver detalle de A & B <huerto> "sur"', exact=True)
        expect(nueva).to_be_visible()
        nueva.focus()
        nueva.press("Enter")
        pagina.get_by_role("button", name="Eliminar zona", exact=True).click()
        pagina.get_by_role("button", name="Eliminar", exact=True).click()
        expect(pagina.get_by_role("button", name="Deshacer eliminación", exact=True)).to_be_visible()
        pagina.get_by_role("button", name="Deshacer eliminación", exact=True).click()
        expect(pagina.get_by_text("Zonas: 6 de 6", exact=True)).to_be_visible()
        nueva.focus()
        nueva.press("Enter")
        pagina.get_by_role("button", name="Eliminar zona", exact=True).click()
        pagina.get_by_role("button", name="Eliminar", exact=True).click()
        pagina.wait_for_timeout(10500)
        expect(pagina.get_by_text("Zonas: 5 de 6", exact=True)).to_be_visible()
        expect(pagina.get_by_role("main").get_by_role("button", name="Añadir zona", exact=True)).to_be_enabled()

        pagina.get_by_role("button", name="Cambiar modo claro u oscuro", exact=True).click()
        expect(pagina.locator("body")).to_have_class(re.compile(".*body--dark.*"))
        pagina.get_by_role("button", name="Cerrar sesión", exact=True).click()
        expect(pagina).to_have_url(url + "/login")
        expect(pagina.locator("body")).to_have_class(re.compile(".*body--dark.*"))
        pagina.set_viewport_size({"width": 360, "height": 800})
        capturar("login-movil-oscuro.png")
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        # Nombre duplicado: error en la misma pantalla, sin iniciar sesión.
        pagina.get_by_role("tab", name="Crear cuenta", exact=True).click()
        expect(pagina.get_by_label("Usuario", exact=True)).to_be_focused()
        pagina.get_by_label("Usuario", exact=True).fill("ana_ux")
        pagina.get_by_label("Contraseña", exact=True).fill("secreto1")
        pagina.get_by_label("Repite la contraseña", exact=True).fill("secreto1")
        pagina.get_by_label("Usuario", exact=True).press("Tab")
        expect(pagina.get_by_text("Usa de 3 a 20 letras", exact=False)).not_to_be_visible()
        pagina.get_by_label("Usuario", exact=True).press("Enter")
        expect(pagina.get_by_text("Ese nombre de usuario ya está en uso", exact=True)).to_be_visible()
        crear_cuenta("luis_ux")
        pagina.goto(url + "/historial?zona=z1")
        expect(pagina.get_by_text("Aún no hay zonas para consultar.", exact=False)).to_be_visible()
        pagina.get_by_role("button", name="Cerrar sesión", exact=True).click()
        expect(pagina).to_have_url(url + "/login")
        pagina.get_by_label("Usuario", exact=True).fill("ANA_UX")
        pagina.get_by_label("Contraseña", exact=True).fill("incorrecta")
        pagina.get_by_label("Contraseña", exact=True).press("Enter")
        expect(pagina.get_by_text("Usuario o contraseña incorrectos", exact=True)).to_be_visible()
        pagina.get_by_label("Contraseña", exact=True).fill("secreto1")
        pagina.get_by_label("Usuario", exact=True).press("Enter")
        expect(pagina.get_by_text("Zonas: 5 de 6", exact=True)).to_be_visible()
        expect(pagina.get_by_role("button", name="Programación", exact=True)).to_be_visible()
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert pagina.locator(".menu-texto").first.is_hidden()
        capturar("panel-movil.png")
        for ruta, archivo in (("/alarmas", "alarmas-360.png"),
                              ("/historial", "historial-360.png"),
                              ("/actividad", "actividad-360.png"),
                              ("/programacion", "programacion-360.png")):
            pagina.goto(url + ruta)
            expect(pagina.get_by_role("main")).to_be_visible()
            assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), ruta
            capturar(archivo)
        assert not errores, errores
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servidor", type=int)
    parser.add_argument("--navegador", help="Ruta del ejecutable Chromium, Chrome o Edge")
    args = parser.parse_args()
    if args.servidor:
        servidor(args.servidor)
        return
    salida = Path("docs/capturas").resolve()
    salida.mkdir(parents=True, exist_ok=True)
    registro = Path("dist/validacion-ux").resolve()
    registro.mkdir(parents=True, exist_ok=True)
    (registro / "resultado.json").write_text('{"resultado": "EN CURSO"}', encoding="utf-8")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        puerto = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="invernadero-ux-") as temporal:
        entorno = dict(os.environ, NICEGUI_STORAGE_PATH=temporal, PYTHONIOENCODING="utf-8")
        with (registro / "servidor.log").open("w", encoding="utf-8") as archivo_registro:
            proceso = subprocess.Popen([sys.executable, "-m", "tests.comprobar_interfaz", "--servidor", str(puerto)],
                                       env=entorno, stdout=archivo_registro, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                url = f"http://127.0.0.1:{puerto}"
                for _ in range(120):
                    if proceso.poll() is not None:
                        raise RuntimeError("El servidor no pudo arrancar: revisa servidor.log")
                    try:
                        with urlopen(url + "/login", timeout=1) as respuesta:
                            if respuesta.status == 200:
                                break
                    except OSError:
                        time.sleep(0.5)
                else:
                    raise RuntimeError("El servidor no respondió: revisa servidor.log")
                comprobar(url, salida, args.navegador)
                (registro / "resultado.json").write_text('{"resultado": "OK"}', encoding="utf-8")
                print("Interfaz verificada. Capturas y registro en", salida)
            except Exception as error:
                (registro / "resultado.json").write_text(json.dumps({"resultado": "ERROR", "error": str(error)},
                                                                 ensure_ascii=False, indent=2), encoding="utf-8")
                raise
            finally:
                proceso.terminate()
                proceso.wait(timeout=15)


if __name__ == "__main__":
    main()
