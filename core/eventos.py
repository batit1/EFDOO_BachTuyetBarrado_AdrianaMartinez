"""Patrón Observer: un bus de eventos al que se suscriben los interesados.

Quien produce un evento (sensor, alarma...) no conoce a quien lo consume
(interfaz, registro, etc.): solo publica. Así los módulos quedan desacoplados.
"""
import logging
import threading
from collections import defaultdict

LECTURA = "lectura"
ALARMA_NUEVA = "alarma_nueva"
ALARMA_CAMBIO = "alarma_cambio"
ACTUADOR_CAMBIO = "actuador_cambio"
ERROR_LECTURA = "error_lectura"


class BusEventos:
    def __init__(self):
        self._suscriptores = defaultdict(list)
        self._candado = threading.Lock()

    def suscribir(self, tipo: str, callback) -> None:
        with self._candado:
            self._suscriptores[tipo].append(callback)

    def desuscribir(self, tipo: str, callback) -> None:
        with self._candado:
            if callback in self._suscriptores[tipo]:
                self._suscriptores[tipo].remove(callback)

    def publicar(self, tipo: str, **datos) -> None:
        with self._candado:
            destinatarios = list(self._suscriptores[tipo])
        for callback in destinatarios:
            try:
                callback(**datos)
            except Exception:  # un observador roto no debe tumbar a los demás
                logging.getLogger(__name__).exception(
                    "Error en suscriptor del evento %s", tipo)
