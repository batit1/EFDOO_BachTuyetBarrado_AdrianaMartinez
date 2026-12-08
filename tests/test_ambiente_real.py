import os
import unittest
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from auth.usuarios import Usuario
from core.alarma import GestorAlarmas
from core.clima import ClimaExterior, EVENTOS_CLIMA, RelojSimulado
from core.cultivo import TOMATE, BROCOLI
from core.eventos import BusEventos
from core.excepciones import (ActuadorAveriadoError, ActuadorNoEncontradoError,
                              ConfiguracionInvalidaError, ZonaNoEncontradaError)
from core.fallos import PlanificadorFallos
from core.invernadero import ConstructorZona, Invernadero
from core.prediccion import PredictorLineal
from core.simulador import Simulador
from tests.base import ConBaseDatos, Reloj


class TestClima(unittest.TestCase):
    def test_ciclo_de_24_horas_y_no_de_dos_minutos(self):
        reloj = Reloj(hora=3)
        clima = ClimaExterior(reloj, 7, eventos=())
        noche = clima.estado()
        self.assertEqual(noche.luz, 0)
        reloj.poner(13)
        dia = clima.estado()
        self.assertGreater(dia.luz, 50000)
        self.assertGreater(dia.temperatura, noche.temperatura)
        reloj.avanzar(86400)
        self.assertEqual(clima.estado().temperatura, dia.temperatura)

    def test_eventos_espontaneos_y_efectos_por_cultivo(self):
        for evento in EVENTOS_CLIMA:
            with self.subTest(evento=evento.nombre):
                reloj = Reloj(hora=22 if evento.nombre == "Helada" else 12)
                corto = replace(evento, espera_h=0.001, duracion_h=(1, 1))
                clima = ClimaExterior(reloj, 12, eventos=(corto,))
                normal = ClimaExterior(reloj, 12, eventos=())
                reloj.avanzar(1800)
                estado, base = clima.estado(), normal.estado()
                self.assertIn(evento.nombre, estado.eventos)
                self.assertAlmostEqual(estado.temperatura - base.temperatura, evento.temperatura)
                if evento.nombre == "Nublado":
                    self.assertLess(estado.luz, base.luz / 2)
                if evento.nombre == "Ventolera":
                    self.assertGreater(estado.viento, base.viento)
                self.assertNotEqual(clima.condiciones_cultivo(TOMATE), clima.condiciones_cultivo(BROCOLI))

    def test_consultas_frecuentes_no_cambian_la_secuencia(self):
        reloj = Reloj()
        frecuente = ClimaExterior(reloj, 123)
        diferido = ClimaExterior(reloj, 123)
        for _ in range(24 * 90):
            reloj.avanzar(3600)
            frecuente.estado()
        self.assertEqual(frecuente.estado(), diferido.estado())

    def test_reloj_acelerado_y_retroceso_del_reloj_fuente(self):
        reloj = Reloj()
        with patch.dict(os.environ, {"SIM_VELOCIDAD": "60"}):
            simulado = RelojSimulado(reloj)
        inicio = simulado()
        reloj.avanzar(60)
        self.assertEqual(simulado(), inicio + timedelta(hours=1))
        reloj.avanzar(-120)
        self.assertEqual(simulado(), inicio + timedelta(hours=1))

    def test_velocidad_invalida_es_excepcion_del_dominio(self):
        for valor in ("no", "0", "-1", "nan", "inf"):
            with self.subTest(valor=valor), patch.dict(os.environ, {"SIM_VELOCIDAD": valor}):
                with self.assertRaises(ConfiguracionInvalidaError):
                    RelojSimulado()


class TestPrediccion(unittest.TestCase):
    def setUp(self):
        self.reloj = Reloj()
        self.predictor = PredictorLineal()

    def cargar(self, valores, paso=30):
        for valor in valores:
            self.predictor.registrar("z1", "temperatura", self.reloj(), valor)
            self.reloj.avanzar(paso)

    def test_anticipa_subida_y_bajada_en_menos_de_15_min(self):
        for valores, direccion in (([23, 23.2, 23.4, 23.6, 23.8], "alta"),
                                    ([23, 22.8, 22.6, 22.4, 22.2], "baja")):
            self.predictor = PredictorLineal()
            self.cargar(valores)
            aviso = self.predictor.prever("z1", "temperatura", (18, 28), self.reloj())
            self.assertEqual(aviso["direccion"], direccion)
            self.assertGreater(aviso["segundos"], 0)
            self.assertLess(aviso["segundos"], 900)

    def test_no_predice_con_ruido_pocos_datos_plano_o_fuera_de_rango(self):
        for valores in ([23, 24], [23] * 5, [20, 25, 21, 24, 22], [28, 29, 30, 31, 32]):
            self.predictor = PredictorLineal()
            self.cargar(valores)
            self.assertIsNone(self.predictor.prever("z1", "temperatura", (18, 28), self.reloj()))

    def test_datos_obsoletos_y_duplicados_no_producen_avisos(self):
        self.cargar([23, 23.2, 23.4, 23.6, 23.8])
        self.reloj.avanzar(121)
        self.assertIsNone(self.predictor.prever("z1", "temperatura", (18, 28), self.reloj()))
        for valor in range(10):
            self.predictor.registrar("z2", "temperatura", self.reloj(), valor)
        self.assertIsNone(self.predictor.prever("z2", "temperatura", (0, 20), self.reloj()))

    def test_no_avisa_mas_alla_del_horizonte_y_aisla_zonas(self):
        self.cargar([20, 20.01, 20.02, 20.03, 20.04])
        self.assertIsNone(self.predictor.prever("z1", "temperatura", (18, 28), self.reloj()))
        self.assertIsNone(self.predictor.prever("z2", "temperatura", (18, 28), self.reloj()))


class TestMotorReal(ConBaseDatos):
    def setUp(self):
        super().setUp()
        self.reloj = Reloj()
        self.inv = Invernadero(reloj=self.reloj, semilla=9, velocidad=1, escalado_minutos=10)
        self.ana = self.inv.registrar("ana", "secreto1")
        self.luis = self.inv.registrar("luis", "secreto1")
        self.id = self.inv.anadir_zona(self.ana, "Tomates", "Tomate")
        self.zona = self.inv._zona("ana", self.id)
        self.motor = self.inv._simulador

    def tearDown(self):
        self.inv.detener()
        super().tearDown()

    def paso(self, segundos=30):
        self.reloj.avanzar(segundos)
        self.motor.paso()

    def test_watchdog_sin_ninguna_lectura_y_recuperacion_automatica(self):
        for sensor in self.zona.sensores:
            sensor.desconectar()
        self.paso(61)
        fallos = [a for a in self.inv.alarmas(self.ana, True) if a["tipo"] == "FALLO"]
        self.assertEqual(len(fallos), 3)
        self.motor.vigilar()
        self.assertEqual(len(self.inv.alarmas(self.ana, True)), 3)
        self.assertTrue(all(v[0] is None for v in self.inv.instantanea(self.ana)[0]["lecturas"].values()))
        for sensor in self.zona.sensores:
            sensor.reconectar()
        self.paso()
        self.assertFalse(any(a["tipo"] == "FALLO" for a in self.inv.alarmas(self.ana, True)))
        self.assertTrue(all(a["ts_resuelta"] for a in self.inv.alarmas(self.ana) if a["tipo"] == "FALLO"))
        self.assertEqual(self.inv.alarmas(self.luis), [])

    def test_averia_no_bloquea_los_otros_actuadores(self):
        ventilacion, riego, _ = self.zona.actuadores
        ventilacion.averiar()
        self.zona.sensores[1].forzar(-25)
        self.paso()
        self.assertTrue(riego.activo)
        self.assertTrue(any("averiado" in a["descripcion"] for a in self.inv.alarmas(self.ana, True)))
        ventilacion.reparar()
        self.paso()
        self.assertFalse(any("averiado" in a["descripcion"] for a in self.inv.alarmas(self.ana, True)))

    def test_escalado_sin_lecturas_y_no_escalado_si_reconocida(self):
        gestor = self.inv._gestor
        gestor.sincronizar(self.id, ["A", "B"], "FALLO")
        a, b = gestor.abiertas
        gestor.reconocer(b.id, self.ana)
        self.reloj.avanzar(599)
        gestor.escalar()
        self.assertEqual(a.severidad, "AVISO")
        self.reloj.avanzar(1)
        gestor.escalar()
        self.assertEqual(a.severidad, "CRITICA")
        self.assertEqual(b.severidad, "AVISO")
        filas = {a["id"]: a for a in self.inv.alarmas(self.ana)}
        self.assertEqual(filas[a.id]["severidad"], "CRITICA")

    def test_resolver_conserva_reconocida_por_y_fecha_exacta(self):
        gestor = self.inv._gestor
        gestor.sincronizar(self.id, ["Temperatura alta"], "UMBRAL")
        alarma = gestor.abiertas[0]
        gestor.reconocer(alarma.id, self.ana)
        antes = self.inv.alarmas(self.ana)[0]
        self.reloj.avanzar(60)
        gestor.sincronizar(self.id, [], "UMBRAL")
        despues = self.inv.alarmas(self.ana)[0]
        self.assertEqual(despues["estado"], "Resuelta")
        self.assertEqual(despues["reconocida_por"], "ana")
        self.assertEqual(despues["ts_reconocida"], antes["ts_reconocida"])
        self.assertNotEqual(despues["ts_resuelta"], antes["ts_reconocida"])

    def test_resuelve_sin_reconocer_y_no_inventa_auditoria(self):
        self.zona.sensores[0].forzar(15)
        self.paso()
        alarma = next(a for a in self.inv.alarmas(self.ana) if a["descripcion"] == "Temperatura alta")
        self.zona.sensores[0].forzar(0)
        self.paso()
        fila = next(a for a in self.inv.alarmas(self.ana) if a["id"] == alarma["id"])
        self.assertEqual(fila["estado"], "Resuelta")
        self.assertIsNone(fila["reconocida_por"])
        self.assertIsNone(fila["ts_reconocida"])

    def test_lectura_recuperada_conserva_auditoria_si_se_habia_reconocido(self):
        sensor = self.zona.sensores[0]
        sensor.forzar(15)
        self.paso()
        alarma = next(a for a in self.inv.alarmas(self.ana) if a["descripcion"] == "Temperatura alta")
        self.inv.reconocer_alarma(alarma["id"], self.ana)
        reconocida = next(a for a in self.inv.alarmas(self.ana) if a["id"] == alarma["id"])
        sensor.forzar(0)
        self.paso()
        resuelta = next(a for a in self.inv.alarmas(self.ana) if a["id"] == alarma["id"])
        self.assertEqual(resuelta["estado"], "Resuelta")
        self.assertEqual(resuelta["reconocida_por"], "ana")
        self.assertEqual(resuelta["ts_reconocida"], reconocida["ts_reconocida"])

    def test_alarma_no_se_resuelve_por_falta_de_datos(self):
        self.zona.sensores[0].forzar(15)
        self.paso()
        self.zona.sensores[0].desconectar()
        self.paso(61)
        self.assertTrue(any(a["descripcion"] == "Temperatura alta" for a in self.inv.alarmas(self.ana, True)))

    def test_manual_apagado_tiene_prioridad_caduca_y_se_audita(self):
        riego = self.zona.actuadores[1]
        self.inv.configurar_actuador(self.ana, self.id, riego.id, "MANUAL", False, 120)
        self.zona.sensores[1].forzar(-25)
        self.paso(60)
        self.assertFalse(riego.activo)
        self.assertEqual(riego.modo, "MANUAL")
        self.assertEqual(self.inv.eventos(self.ana)[0]["accion"], "Modo de actuador")
        self.paso(60)
        self.assertEqual(riego.modo, "AUTO")
        self.assertTrue(riego.activo)
        modo = next(f for f in self.repo.modos_actuadores(self.id) if f["actuador_id"] == riego.id)
        self.assertEqual((modo["modo"], modo["usuario"]), ("AUTO", "Sistema"))

    def test_manual_no_modifica_huerto_ajeno_ni_actuador_inexistente(self):
        with self.assertRaises(ZonaNoEncontradaError):
            self.inv.configurar_actuador(self.luis, self.id, "R-z1", "MANUAL", True)
        with self.assertRaises(ActuadorNoEncontradoError):
            self.inv.configurar_actuador(self.ana, self.id, "ajeno", "MANUAL", True)
        for modo, segundos in (("OTRO", 10), ("MANUAL", 0), ("MANUAL", float("nan"))):
            with self.assertRaises(ConfiguracionInvalidaError):
                self.inv.configurar_actuador(self.ana, self.id, "R-z1", modo, True, segundos)
        self.zona.actuadores[1].averiar()
        with self.assertRaises(ActuadorAveriadoError):
            self.inv.configurar_actuador(self.ana, self.id, "R-z1", "MANUAL", True)

    def test_modo_y_alarma_sobreviven_al_reinicio(self):
        self.inv.configurar_actuador(self.ana, self.id, "R-z1", "MANUAL", False, 600)
        self.inv._gestor.sincronizar(self.id, ["Sensor T-z1 sin datos"], "FALLO")
        self.reloj.avanzar(300)
        otro = Invernadero(reloj=self.reloj, semilla=9, velocidad=1)
        try:
            self.assertEqual(otro.instantanea(self.ana)[0]["actuadores"][1]["modo"], "MANUAL")
            self.assertEqual(len(otro._gestor.abiertas), 1)
            self.reloj.avanzar(301)
            otro._simulador.paso()
            self.assertEqual(otro.instantanea(self.ana)[0]["actuadores"][1]["modo"], "AUTO")
        finally:
            otro.detener()

    def test_prediccion_integrada_no_se_duplica_y_se_resuelve(self):
        for i in range(5):
            self.motor._predictor.registrar(self.id, "temperatura", self.reloj(), 23 + i * 0.2)
            self.reloj.avanzar(30)
        self.motor._predecir(self.zona, self.reloj())  # sensor todavía sin lectura: no avisa
        self.assertEqual(self.inv.alarmas(self.ana), [])
        self.zona.sensores[0].leer()
        self.motor._predecir(self.zona, self.reloj())
        self.motor._predecir(self.zona, self.reloj())
        self.assertEqual(len([a for a in self.inv.alarmas(self.ana) if a["tipo"] == "PREDICTIVA"]), 1)
        self.reloj.avanzar(121)
        self.motor._predecir(self.zona, self.reloj())
        self.assertFalse(any(a["tipo"] == "PREDICTIVA" for a in self.inv.alarmas(self.ana, True)))

    def test_paso_no_duplica_muestras_en_el_mismo_instante(self):
        self.motor.paso()
        self.motor.paso()
        self.assertEqual(len(self.inv.lecturas(self.ana, self.id, "temperatura")), 1)


class TestFallos(unittest.TestCase):
    def test_fallos_y_recuperacion_espontaneos_reproducibles(self):
        reloj = Reloj()
        parametros = {"sensor": (30, (120, 120)), "actuador": (60, (180, 180))}
        uno = PlanificadorFallos(42, parametros)
        otro = PlanificadorFallos(42, parametros)
        estados = []
        for _ in range(60):
            estado = uno.averiado("T-z1", "sensor", reloj())
            self.assertEqual(estado, otro.averiado("T-z1", "sensor", reloj()))
            estados.append(estado)
            reloj.avanzar(10)
        self.assertIn(True, estados)
        self.assertTrue(any(a and not b for a, b in zip(estados, estados[1:])))

    def test_sensores_con_semilla_reproducen_las_mismas_lecturas(self):
        reloj = Reloj()
        def construir():
            clima = ClimaExterior(reloj, 42)
            return (ConstructorZona("z1", "A", reloj=reloj, semilla=42, clima=clima)
                    .cultivo(TOMATE).equipamiento_estandar().construir())
        una, otra = construir(), construir()
        for _ in range(20):
            reloj.avanzar(30)
            self.assertEqual([s.leer() for s in una.sensores], [s.leer() for s in otra.sensores])
