"""Modo demostración y avisos de móvil: alarmas rápidas, escalado a los 30 s y contenido de los avisos."""
import json
import os
import unittest
from unittest.mock import patch

from configuracion import Configuracion, modo_demo_activo
from core.demo import ESCALADO_DEMO_MINUTOS, InvernaderoDemo
from core.excepciones import ConfiguracionInvalidaError, ZonaNoEncontradaError
from core.invernadero import Invernadero
from tests.base import ConBaseDatos, Reloj
from ui.avisos import (CONSEJO_GENERICO, SERVICE_WORKER_JS, aviso_de_prueba,
                       construir_aviso, describir)


class TestConfiguracionDemo(unittest.TestCase):
    def test_por_defecto_esta_desactivado_y_acepta_valores_verdaderos(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MODO_DEMO", None)
            self.assertFalse(modo_demo_activo())
            self.assertFalse(Configuracion.desde_entorno().modo_demo)
        for valor in ("1", "true", "SI", " sí "):
            with patch.dict(os.environ, {"MODO_DEMO": valor}):
                self.assertTrue(modo_demo_activo(), valor)
        for valor in ("0", "no", "", "quizá"):
            with patch.dict(os.environ, {"MODO_DEMO": valor}):
                self.assertFalse(modo_demo_activo(), valor)


class TestInvernaderoDemo(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.reloj = Reloj()
        self.inv = InvernaderoDemo(reloj=self.reloj, semilla=9, velocidad=1)
        self.ana = self.inv.registrar("ana", "secreto1")
        self.luis = self.inv.registrar("luis", "secreto1")
        self.id = self.inv.anadir_zona(self.ana, "Tomates", "Tomate")
        self.motor = self.inv._simulador

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def paso(self, segundos=1):
        """Avanza de segundo en segundo, como el ciclo real del simulador."""
        for _ in range(segundos):
            self.reloj.avanzar(1)
            self.motor.paso()

    def abiertas(self, tipo=None):
        return [a for a in self.inv.alarmas(self.ana, True) if tipo in (None, a["tipo"])]

    def esperar_alarma(self, descripcion, limite_s=30):
        for segundo in range(1, limite_s + 1):
            self.paso()
            if any(a["descripcion"] == descripcion for a in self.abiertas()):
                return segundo
        self.fail(f"«{descripcion}» no saltó en {limite_s} s")

    def test_el_modo_demo_escala_en_30_s_y_el_normal_sigue_en_10_minutos(self):
        self.assertTrue(InvernaderoDemo.MODO_DEMO)
        self.assertFalse(getattr(Invernadero, "MODO_DEMO", False))
        self.assertEqual(self.inv._gestor._escalado_s, ESCALADO_DEMO_MINUTOS * 60)
        normal = Invernadero(reloj=self.reloj, semilla=9, velocidad=1)
        self.assertEqual(normal._gestor._escalado_s, 600)

    def test_ola_de_calor_provoca_alarma_de_umbral_en_pocos_segundos(self):
        self.paso()
        texto = self.inv.provocar_incidente(self.ana, self.id, "calor")
        self.assertIn("Ola de calor", texto)
        self.assertIn("30 s", texto)
        segundos = self.esperar_alarma("Temperatura alta")
        self.assertLessEqual(segundos, 20)
        alarma = next(a for a in self.abiertas() if a["descripcion"] == "Temperatura alta")
        self.assertEqual((alarma["tipo"], alarma["severidad"]), ("UMBRAL", "AVISO"))

    def test_la_alarma_se_vuelve_critica_a_los_30_s_sin_reconocer(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "calor")
        self.esperar_alarma("Temperatura alta")
        self.paso(25)
        self.assertEqual(self.abiertas("UMBRAL")[0]["severidad"], "AVISO")
        self.paso(10)
        self.assertEqual(self.abiertas("UMBRAL")[0]["severidad"], "CRITICA")

    def test_reconocer_a_tiempo_evita_el_escalado(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "calor")
        self.esperar_alarma("Temperatura alta")
        self.inv.reconocer_alarma(self.abiertas("UMBRAL")[0]["id"], self.ana)
        self.paso(60)
        alarma = self.abiertas("UMBRAL")[0]
        self.assertEqual((alarma["estado"], alarma["severidad"]), ("Reconocida", "AVISO"))

    def test_averia_genera_alarma_de_fallo_al_instante_y_se_repara(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "averia")
        self.paso()
        fallos = self.abiertas("FALLO")
        self.assertEqual([a["descripcion"] for a in fallos], ["Actuador V-z1 averiado"])
        self.assertEqual(self.inv.restablecer_incidentes(self.ana), 1)
        self.paso()
        self.assertEqual(self.abiertas("FALLO"), [])

    def test_restablecer_devuelve_la_temperatura_a_rango_y_resuelve_la_alarma(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "completo")
        self.esperar_alarma("Temperatura alta")
        self.assertEqual(self.inv.restablecer_incidentes(self.ana), 1)
        for _ in range(60):
            self.paso()
        self.assertEqual(self.abiertas(), [])
        self.assertEqual(self.inv.restablecer_incidentes(self.ana), 0)

    def test_un_incidente_repetido_no_se_duplica(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "calor")
        self.assertIn("ya tiene", self.inv.provocar_incidente(self.ana, self.id, "calor"))
        self.inv.provocar_incidente(self.ana, self.id, "averia")
        self.assertIn("ya tiene", self.inv.provocar_incidente(self.ana, self.id, "averia"))

    def test_solo_se_pueden_provocar_incidentes_en_el_propio_huerto(self):
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.provocar_incidente(self.luis, self.id, "calor")
        with self.assertRaises(ConfiguracionInvalidaError):
            self.inv.provocar_incidente(self.ana, self.id, "terremoto")
        self.assertEqual(self.inv.restablecer_incidentes(self.luis), 0)

    def test_los_incidentes_quedan_en_la_bitacora(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "calor")
        self.inv.restablecer_incidentes(self.ana)
        acciones = [e["accion"] for e in self.inv.eventos(self.ana)]
        self.assertIn("Simular incidente", acciones)
        self.assertIn("Restablecer incidentes", acciones)

    def test_eliminar_la_zona_olvida_sus_incidentes(self):
        self.paso()
        self.inv.provocar_incidente(self.ana, self.id, "completo")
        self.inv.eliminar_zona(self.ana, self.id)
        self.assertEqual((self.inv._calor, self.inv._averias), (set(), {}))


class TestAvisosMovil(unittest.TestCase):
    def alarma(self, **cambios):
        base = {"id": 7, "descripcion": "Temperatura alta", "zona": "Tomates", "severidad": "AVISO",
                "ts": "2026-12-13T10:05:22", "tipo": "UMBRAL", "estado": "Activa"}
        return {**base, **cambios}

    def test_aviso_leve_es_discreto_y_se_cierra_solo(self):
        aviso = construir_aviso(self.alarma())
        self.assertEqual((aviso["clase"], aviso["rol"], aviso["persistente"]), ("aviso", "status", False))
        self.assertEqual(aviso["titulo"], "Aviso · Tomates")
        self.assertEqual(aviso["hora"], "10:05")
        self.assertGreater(aviso["segundos"], 0)

    def test_aviso_critico_es_persistente_con_sirena_y_vibracion_largas(self):
        leve, critico = construir_aviso(self.alarma()), construir_aviso(self.alarma(severidad="CRITICA"))
        self.assertEqual((critico["clase"], critico["rol"], critico["persistente"], critico["segundos"]),
                         ("critica", "alert", True, None))
        self.assertGreater(sum(critico["vibracion"]), sum(leve["vibracion"]))
        self.assertGreater(sum(ms for _, ms in critico["tono"]), sum(ms for _, ms in leve["tono"]))
        self.assertTrue(critico["titulo"].startswith("Alarma crítica"))

    def test_el_aviso_es_serializable_y_respeta_el_silencio(self):
        aviso = construir_aviso(self.alarma(severidad="CRITICA"), silencio=True)
        self.assertTrue(json.loads(json.dumps(aviso))["silencio"])
        self.assertFalse(construir_aviso(self.alarma())["silencio"])

    def test_severidad_desconocida_se_trata_como_aviso(self):
        self.assertEqual(construir_aviso(self.alarma(severidad="RARA"))["clase"], "aviso")

    def test_describe_las_alarmas_con_lenguaje_de_persona(self):
        titulo, consejo = describir("Actuador V-z1 averiado")
        self.assertEqual(titulo, "Ventilación averiada")
        self.assertIn("averiado", consejo)
        self.assertEqual(describir("Actuador R-z2 averiado")[0], "Riego averiado")
        self.assertEqual(describir("Sensor H-z3 sin datos")[0], "Sensor de humedad sin datos")
        self.assertIn("ventilación", describir("Temperatura alta")[1])
        self.assertEqual(describir("Algo inesperado"), ("Algo inesperado", CONSEJO_GENERICO))

    def test_aviso_de_prueba_y_service_worker(self):
        prueba = aviso_de_prueba()
        self.assertEqual((prueba["severidad"], prueba["id"]), ("CRITICA", 0))
        self.assertIn("notificationclick", SERVICE_WORKER_JS)
        self.assertIn("/alarmas", SERVICE_WORKER_JS)


if __name__ == "__main__":
    unittest.main()