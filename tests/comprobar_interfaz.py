"""Prueba opcional en navegador real: python -m tests.comprobar_interfaz.

Requiere Playwright (pip install playwright) y Edge, o --navegador RUTA.
Usa SQLite en memoria y sesiones temporales; no toca los datos de la aplicación.
Guarda capturas y el registro en dist/validacion-ux/.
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
    consultar = aplicacion.invernadero.lecturas
    primera = True

    def lecturas_al_arrancar(*args, **kwargs):
        # Reproduce de forma determinista la espera inicial, sin depender de la velocidad del sensor.
        nonlocal primera
        if primera:
            primera = False
            return []
        return consultar(*args, **kwargs)

    with patch.object(aplicacion.invernadero, "lecturas", side_effect=lecturas_al_arrancar):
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
        pagina.goto(url + "/login")
        expect(pagina.get_by_label("Usuario", exact=True)).to_be_focused()
        pagina.get_by_label("Usuario", exact=True).fill("admin")
        pagina.get_by_label("Usuario", exact=True).press("Enter")
        expect(pagina.get_by_label("Contraseña", exact=True)).to_be_focused()
        pagina.get_by_label("Contraseña", exact=True).fill("admin123")
        pagina.get_by_label("Contraseña", exact=True).press("Enter")
        expect(pagina.get_by_text("Zonas: 5 de 6", exact=True)).to_be_visible()
        expect(pagina.get_by_role("button", name="Panel", exact=True)).to_have_attribute("aria-current", "page")
        expect(pagina).to_have_title("Panel · Invernadero")
        pagina.screenshot(path=str(salida / "panel.png"), full_page=True)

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
        expect(pagina.get_by_text("Esperando las primeras lecturas.", exact=False)).to_be_visible()
        expect(pagina.get_by_text("Última lectura:", exact=False)).to_be_visible()
        pagina.get_by_role("button", name="Actualizar", exact=True).click()
        pagina.screenshot(path=str(salida / "historial.png"), full_page=True)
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
        pagina.screenshot(path=str(salida / "programacion.png"), full_page=True)

        pagina.get_by_role("button", name="Alarmas", exact=True).click()
        expect(pagina.get_by_role("button", name="Simular prueba", exact=True)).not_to_be_visible()
        pagina.get_by_text("Herramientas de simulación", exact=True).click()
        pagina.get_by_role("button", name="Simular prueba", exact=True).click()
        expect(pagina.get_by_role("button", name="Reconocer", exact=True).first).to_be_visible(timeout=25000)
        pagina.get_by_role("button", name="Panel", exact=True).click()
        expect(pagina.get_by_text("Requiere atención", exact=True)).to_be_visible()
        expect(pagina.get_by_role("button", name="Ver alarmas pendientes", exact=False)).to_be_visible()
        pagina.wait_for_function("document.querySelector('[data-zona=\"z1\"] .giro')")
        pagina.evaluate("""() => {
          window.ventilador = document.querySelector('[data-zona="z1"] .giro');
          window.animacion = ventilador.getAnimations()[0];
          window.tiempoAnimacion = animacion.currentTime;
          window.base = document.querySelector('[data-zona="z1"] .base');
          window.pulso = base.getAnimations()[0];
        }""")
        pagina.wait_for_timeout(2300)
        assert pagina.evaluate("""() => ventilador === document.querySelector('[data-zona="z1"] .giro') &&
          animacion === ventilador.getAnimations()[0] && animacion.currentTime > tiempoAnimacion + 1500 &&
          pulso === base.getAnimations()[0]""")
        zona.focus()
        zona.press("Enter")
        pagina.get_by_role("button", name="Forzar riego", exact=True).click()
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

        # Sexta zona con metacaracteres: SVG válido, límite visible y recuperación al eliminar.
        pagina.get_by_role("button", name="Añadir zona", exact=True).click()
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
        expect(pagina.get_by_text("Zonas: 5 de 6", exact=True)).to_be_visible()
        expect(pagina.get_by_role("main").get_by_role("button", name="Añadir zona", exact=True)).to_be_enabled()

        pagina.get_by_role("button", name="Cambiar modo claro u oscuro", exact=True).click()
        expect(pagina.locator("body")).to_have_class(re.compile(".*body--dark.*"))
        pagina.get_by_role("button", name="Cerrar sesión", exact=True).click()
        expect(pagina.locator("body")).to_have_class(re.compile(".*body--dark.*"))
        pagina.set_viewport_size({"width": 375, "height": 812})
        expect(pagina.get_by_role("button", name="Visitante", exact=True)).to_have_css("color", "rgb(165, 214, 167)")
        pagina.screenshot(path=str(salida / "login-movil-oscuro.png"), full_page=True)
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        pagina.get_by_role("button", name="Visitante", exact=True).click()
        expect(pagina.get_by_text("Zonas: 5 de 6", exact=True)).to_be_visible()
        expect(pagina.get_by_role("button", name="Programación", exact=True)).not_to_be_visible()
        expect(pagina.get_by_role("button", name="Añadir zona", exact=True)).not_to_be_visible()
        assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert pagina.locator(".menu-texto").first.is_hidden()
        expect(pagina.get_by_text("Cómo usar el plano", exact=True)).to_have_css("color", "rgb(232, 245, 233)")
        pagina.screenshot(path=str(salida / "panel-movil.png"), full_page=True)
        pagina.get_by_role("button", name="Cerrar sesión", exact=True).click()
        pagina.get_by_role("tab", name="Crear cuenta", exact=True).click()
        campo = pagina.get_by_label("Usuario (3-20 letras, números o _)", exact=True)
        expect(campo).to_be_focused()
        campo.fill("ab")
        expect(pagina.get_by_text("Usa de 3 a 20 letras", exact=False)).to_be_visible()
        campo.fill("nueva_ux")
        pagina.get_by_label("Contraseña (mínimo 6)", exact=True).fill("123456")
        pagina.get_by_label("Repite la contraseña", exact=True).fill("distinta")
        expect(pagina.get_by_text("Las contraseñas deben coincidir.", exact=True)).to_be_visible()
        pagina.get_by_label("Repite la contraseña", exact=True).fill("123456")
        pagina.get_by_role("button", name="Crear cuenta y entrar", exact=True).click()
        expect(pagina.get_by_text("Zonas: 0 de 6", exact=True)).to_be_visible()
        assert not errores, errores
        browser.close()
    (salida / "resultado.json").write_text(json.dumps({"resultado": "OK", "errores_js": errores},
                                                     ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servidor", type=int)
    parser.add_argument("--navegador", help="Ruta del ejecutable Chromium, Chrome o Edge")
    args = parser.parse_args()
    if args.servidor:
        servidor(args.servidor)
        return
    salida = Path("dist/validacion-ux").resolve()
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "resultado.json").write_text('{"resultado": "EN CURSO"}', encoding="utf-8")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        puerto = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="invernadero-ux-") as temporal:
        entorno = dict(os.environ, NICEGUI_STORAGE_PATH=temporal, PYTHONIOENCODING="utf-8")
        with (salida / "servidor.log").open("w", encoding="utf-8") as registro:
            proceso = subprocess.Popen([sys.executable, "-m", "tests.comprobar_interfaz", "--servidor", str(puerto)],
                                       env=entorno, stdout=registro, stderr=subprocess.STDOUT,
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
                print("Interfaz verificada. Capturas y registro en", salida)
            except Exception as error:
                (salida / "resultado.json").write_text(json.dumps({"resultado": "ERROR", "error": str(error)},
                                                                 ensure_ascii=False, indent=2), encoding="utf-8")
                raise
            finally:
                proceso.terminate()
                proceso.wait(timeout=15)


if __name__ == "__main__":
    main()
