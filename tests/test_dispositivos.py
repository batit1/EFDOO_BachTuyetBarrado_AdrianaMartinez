import unittest

from core.actuadores import EstadoActuador, Iluminacion, Riego, Ventilacion
from core.excepciones import ActuadorAveriadoError, LecturaInvalidaError
from core.sensores import Sensor, SensorHumedad, SensorLuz, SensorTemperatura
from tests.base import Reloj


class TestSensores(unittest.TestCase):
    def test_sensor_es_abstracto(self):
        with self.assertRaises(TypeError):
            Sensor("S", "z1", 20)  # no se puede instanciar una clase abstracta

    def test_temperatura_y_humedad_dentro_de_rango_fisico(self):
        for sensor in (SensorTemperatura("T", "z1", 22), SensorHumedad("H", "z1", 70)):
            for _ in range(20):
                minimo, maximo = sensor.RANGO_FISICO
                self.assertTrue(minimo <= sensor.leer() <= maximo)

    def test_lectura_imposible_lanza_excepcion(self):
        sensor = SensorHumedad("H", "z1", 70)
        sensor.forzar(500)  # 570 % de humedad: imposible
        with self.assertRaises(LecturaInvalidaError):
            sensor.leer()

    def test_luz_de_noche_es_cero_y_de_dia_es_positiva(self):
        reloj = Reloj(hora=2)
        sensor = SensorLuz("L", "z1", 30000, reloj)
        self.assertEqual(sensor.leer(), 0)
        reloj.poner(13)
        self.assertGreater(sensor.leer(), 20000)

    def test_luz_nunca_es_negativa(self):
        sensor = SensorLuz("L", "z1", 30000, Reloj(hora=2))
        sensor.forzar(-40000)
        self.assertEqual(sensor.leer(), 0)

    def test_la_lampara_suma_luz_al_instante(self):
        sensor = SensorLuz("L", "z1", 30000, Reloj(hora=2))
        sensor.aplicar_efecto(Iluminacion.POTENCIA_LUX)
        self.assertEqual(sensor.leer(), Iluminacion.POTENCIA_LUX)
        sensor.relajar()  # al apagarla no queda "eco"
        self.assertEqual(sensor.leer(), 0)


class TestActuadores(unittest.TestCase):
    def test_polimorfismo_misma_interfaz(self):
        for actuador in (Ventilacion("V", "z1"), Riego("R", "z1"), Iluminacion("I", "z1")):
            self.assertEqual(actuador.efecto(), 0)  # apagado no actúa
            actuador.encender()
            self.assertNotEqual(actuador.efecto(), 0)

    def test_ventilacion_con_histeresis(self):
        v = Ventilacion("V", "z1")
        self.assertTrue(v.debe_activarse(29, 18, 28))
        self.assertFalse(v.debe_activarse(27, 18, 28))
        self.assertFalse(v.debe_apagarse(26, 18, 28, 3))  # aún no baja del margen
        self.assertTrue(v.debe_apagarse(25, 18, 28, 3))

    def test_riego_con_histeresis(self):
        r = Riego("R", "z1")
        self.assertTrue(r.debe_activarse(55, 60, 80))
        self.assertFalse(r.debe_apagarse(62, 60, 80, 3))
        self.assertTrue(r.debe_apagarse(63, 60, 80, 3))

    def test_iluminacion_enciende_si_falta_luz(self):
        i = Iluminacion("I", "z1")
        self.assertTrue(i.debe_activarse(5000, 8000, 40000))
        self.assertFalse(i.debe_activarse(9000, 8000, 40000))

    def test_actuador_averiado_no_se_enciende(self):
        v = Ventilacion("V", "z1")
        v.averiar()
        with self.assertRaises(ActuadorAveriadoError):
            v.encender()
        self.assertIs(v.estado, EstadoActuador.AVERIADO)

    def test_forzar_marca_control_manual_y_origen(self):
        r = Riego("R", "z1")
        r.forzar(5)
        self.assertTrue(r.activo and r.manual)
        self.assertEqual(r.origen, "manual")
        r.cambiar_modo("AUTO")
        r.forzar(5, "programado")
        self.assertEqual(r.origen, "programado")


if __name__ == "__main__":
    unittest.main()
