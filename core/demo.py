"""Modo demostración: incidentes bajo demanda y escalado rápido para presentar el sistema en directo.

InvernaderoDemo especializa la fachada por herencia (principio abierto/cerrado): la clase
Invernadero no cambia y el modo normal sigue sin ofrecer controles para alterar lecturas.
Los incidentes se apoyan en los mismos mecanismos del dominio que ya usan los tests
(Sensor.forzar y Actuador.averiar), así que el resto del sistema reacciona como en una
situación real: umbral, fallo, escalado, reconocimiento y resolución.

Los fallos reales del simulador son raros (de media, uno cada varios días simulados); en una
defensa de 5 minutos no se llegarían a ver. Por eso el modo demo los adelanta, deja constancia
en la bitácora de Actividad y solo existe si se arranca con MODO_DEMO=1.
"""
from threading import RLock

from auth.usuarios import Usuario
from core.actuadores import EstadoActuador
from core.excepciones import ConfiguracionInvalidaError, HuertoError
from core.invernadero import Invernadero

ESCALADO_DEMO_MINUTOS = 0.5  # una alarma sin reconocer pasa de AVISO a CRITICA a los 30 s
MARGEN_CALOR = 12.0  # °C por encima del máximo del cultivo: la ventilación no lo corrige enseguida

INCIDENTES = {
    "calor": "Ola de calor",
    "averia": "Avería de la ventilación",
    "completo": "Ola de calor con la ventilación averiada",
}


class InvernaderoDemo(Invernadero):
    MODO_DEMO = True

    def __init__(self, *args, **opciones):
        opciones.setdefault("escalado_minutos", ESCALADO_DEMO_MINUTOS)
        self._escalado_demo_s = round(opciones["escalado_minutos"] * 60)
        super().__init__(*args, **opciones)
        self._candado_demo = RLock()
        self._calor = set()  # zonas con la ola de calor en curso
        self._averias = {}  # zona -> ids de los actuadores que ha averiado la demo

    def provocar_incidente(self, usuario: Usuario, zona_id: str, tipo: str) -> str:
        """Provoca un incidente en una zona propia y devuelve un texto para mostrar a la persona."""
        if tipo not in INCIDENTES:
            raise ConfiguracionInvalidaError("Incidente de demostración desconocido")
        zona = self._zona(usuario.huerto, zona_id)  # comprueba que la zona es suya
        efectos = []
        with self._candado_demo:
            if tipo in ("calor", "completo") and self._iniciar_calor(zona):
                efectos.append("la temperatura sube 1 °C por segundo")
            if tipo in ("averia", "completo") and self._averiar_ventilacion(zona):
                efectos.append("la ventilación deja de funcionar")
        if not efectos:
            return f"«{zona.nombre}» ya tiene ese incidente en curso."
        self._repo.registrar_evento(usuario.nombre, "Simular incidente",
                                    f"{zona.nombre}: {INCIDENTES[tipo]}")
        return (f"{INCIDENTES[tipo]} en «{zona.nombre}»: {' y '.join(efectos)}. "
                f"El aviso salta en segundos y pasa a crítico a los {self._escalado_demo_s} s "
                "si no lo reconoces.")

    def restablecer_incidentes(self, usuario: Usuario) -> int:
        """Devuelve la normalidad a las zonas propias; devuelve cuántas tenían un incidente."""
        restablecidas = 0
        with self._candado_demo:
            for zona in self._zonas_de(usuario.huerto):
                cambiada = zona.id in self._calor
                if cambiada:
                    self._calor.discard(zona.id)
                    for sensor in zona.sensores:
                        if sensor.VARIABLE == "temperatura":
                            sensor.forzar(0.0, gradual=True)  # vuelve a rango sin saltos
                for id_actuador in self._averias.pop(zona.id, ()):
                    actuador = next((a for a in zona.actuadores if a.id == id_actuador), None)
                    if actuador is not None and actuador.estado is EstadoActuador.AVERIADO:
                        actuador.reparar()
                        cambiada = True
                restablecidas += cambiada
        if restablecidas:
            self._repo.registrar_evento(usuario.nombre, "Restablecer incidentes",
                                        f"{restablecidas} zona(s)")
        return restablecidas

    def eliminar_zona(self, usuario: Usuario, zona_id: str) -> None:
        super().eliminar_zona(usuario, zona_id)
        with self._candado_demo:
            self._calor.discard(zona_id)
            self._averias.pop(zona_id, None)

    # --- Incidentes concretos (se llaman con _candado_demo adquirido) ---
    def _iniciar_calor(self, zona) -> bool:
        if zona.id in self._calor:
            return False
        sensor = next((s for s in zona.sensores if s.VARIABLE == "temperatura"), None)
        if sensor is None:
            raise HuertoError(f"La zona «{zona.nombre}» no tiene sensor de temperatura")
        maximo = zona.perfil.rango("temperatura")[1]
        actual = sensor.valor if sensor.valor is not None else zona.perfil.temp_base
        sensor.forzar(max(0.0, maximo - actual) + MARGEN_CALOR, gradual=True)
        self._calor.add(zona.id)
        return True

    def _averiar_ventilacion(self, zona) -> bool:
        ventilacion = next((a for a in zona.actuadores if a.VARIABLE == "temperatura"), None)
        if ventilacion is None:
            raise HuertoError(f"La zona «{zona.nombre}» no tiene ventilación")
        if ventilacion.estado is EstadoActuador.AVERIADO:
            return False
        ventilacion.averiar()
        self._averias.setdefault(zona.id, set()).add(ventilacion.id)
        return True